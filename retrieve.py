"""chunks.json + sample_submission.json -> submission.json

1) 특약 라우팅: 질문에 특약명이 있으면 해당 섹션을 우선, 없으면 주계약/별첨 쪽을 약하게 우선
2) BM25(Kiwi 형태소) + Dense(bge-m3) -> RRF로 후보 결합
3) Cross-encoder(bge-reranker-v2-m3)로 재정렬 후 섹션 가중치 반영 -> 상위 5개
"""
import argparse
import hashlib
import json
import os
import re
import sys

import numpy as np
import torch
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

sys.stdout.reconfigure(encoding="utf-8")

CHUNKS = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--chunks=")), "chunks.json")
QUESTIONS = "sample_submission.json"
OUT = "submission.json"
EMB_MODEL = "BAAI/bge-m3"
RERANK_MODEL = "Dongjin-kr/ko-reranker"  # 비교 결과 채택 (이전: BAAI/bge-reranker-v2-m3)
N_CAND = 40
TOP_K = 5

# 질문 속 표현 -> 섹션 (긴 패턴 먼저)
ROUTES = [
    (r"보철치료보장특약", "보철치료보장특약A10"),
    (r"크라운치료보장특약", "크라운치료보장특약A10"),
    (r"(특정)?임플란트치조골이식술치료보장특약|치조골이식술.*특약", "특정임플란트치조골이식술치료보장특약A10"),
    (r"대리청구|대신.{0,3}청구.{0,15}특약", "보험금 대리청구 지정서비스특약Ⅱ"),
    (r"단체취급|단체.{0,3}할인", "신한단체취급보험료할인특약Ⅱ"),
    (r"장애인전용", "장애인전용보험전환특약"),
    (r"특정신체부위|보장제한부", "특정신체부위·질병보장제한부 인수특약"),
    (r"표준하체", "표준하체인수특약"),
    (r"주계약", "주계약(ThePride신한우리아이치아보험PlusⅢ)"),
    (r"재해분류표", "[별첨2] 재해분류표"),
    (r"장해분류표", "[별첨2] 장해분류표"),
]
RIDERS = {s for _, s in ROUTES if "특약" in s}

def tokenize(text):
    """어절별 문자 bigram + 숫자/영문 토큰 (kiwipiepy DLL이 이 PC 정책으로 차단되어 대체)."""
    toks = []
    for w in re.findall(r"[가-힣]+|[A-Za-z]+|\d+", text):
        if re.match(r"[가-힣]", w):
            toks += [w[i:i + 2] for i in range(len(w) - 1)] or [w]
        else:
            toks.append(w.lower())
    return toks


NEGATION = r"(말고|외에|외의|이외|을제외|를제외|은제외|빼고|아닌)"


def route(q):
    """질문에 언급된 섹션. '주계약 말고 ~'처럼 부정/제외 표현이 바로 뒤따르는 언급은 무시."""
    qn = q.replace(" ", "")
    hits = []
    for pat, sec in ROUTES:
        for m in re.finditer(pat, qn):
            if re.match(NEGATION, qn[m.end():m.end() + 4]):
                continue
            if sec not in hits:
                hits.append(sec)
            break
    return hits


GUIDE_HINT = r"(안내|체크항목|핵심|몇쪽|쪽에|요약|용어해설|쉽게찾기)"


def section_weight(q_routes, sec, q, args):
    if q_routes:
        return 1.0 if sec in q_routes else args.other_w
    if sec.startswith("안내자료"):
        # 안내자료(앞부분 요약)는 질문이 안내/표/쪽수를 직접 가리킬 때만 감점 없음
        return 1.0 if re.search(GUIDE_HINT, q.replace(" ", "")) else args.guide_w
    if getattr(args, "generic_rider", False) and mentions_generic_rider(q):
        # '특약'만 언급(특약명 없음): 특약 섹션 전체 우대, 주계약은 약하게 감점
        if sec in RIDERS:
            return 1.0
        return args.generic_main_w if sec.startswith("주계약") else 1.0
    # 특약명이 없는 질문: 주계약/별첨 우선, 특약은 약하게 감점
    return args.rider_w if sec in RIDERS else 1.0


def mentions_generic_rider(q):
    """'특약'을 일반적으로 언급하는지 ('특약 말고 ~' 같은 부정은 제외)."""
    qn = q.replace(" ", "")
    for m in re.finditer("특약", qn):
        if not re.match(NEGATION, qn[m.end():m.end() + 4]):
            return True
    return False


def rrf(rank_lists, k=60, weights=None):
    score = {}
    for li, ranks in enumerate(rank_lists):
        wt = weights[li] if weights else 1.0
        for r, idx in enumerate(ranks):
            score[idx] = score.get(idx, 0) + wt / (k + r + 1)
    return score


# 구어체 -> 약관 용어 (질의 확장). 약관 전반에서 쓰이는 일반 용어 대응만 둔다.
SYNONYMS = [
    (r"그만두|해약|깨(고|면|려)", "해지"),
    (r"되돌리|물리(고|려|기)|취소하고싶", "청약 철회"),
    (r"되살리|다시살리|살려", "부활 효력회복"),
    (r"이익.{0,4}나눠|배당", "배당금"),
    (r"젖니|아기\s?이", "유치"),
    (r"어른\s?이|간니", "영구치"),
    (r"이를?뽑|뽑는", "발치"),
    (r"신경치료", "치수치료"),
    (r"스케일링", "치석제거"),
    (r"방사선촬영|엑스레이|X-?ray", "파노라마촬영"),
    (r"세상을?떠나|죽(으면|었)|돌아가시", "사망"),
    (r"쌓인돈|모인돈", "계약자적립액"),
    (r"미리.{0,6}(받|주)", "가지급"),
    (r"늦어지|지연", "지급기일 이자"),
    (r"광고|안내책자|팜플렛", "보험안내자료"),
    (r"설계사", "보험설계사 모집"),
    (r"병력|병원다닌|아팠던", "계약 전 알릴 의무"),
    (r"검진|건강검사", "진단계약 건강진단"),
    (r"부풀려|조작|고쳐", "위조 변조 사실과 다르게"),
    (r"미리.{0,6}한꺼번에|선불", "선납"),
    (r"자동이체|잔액", "자동이체 제1회 보험료"),
    (r"다시이어|이어갈|연장", "갱신"),
    (r"재판|소송|법정", "관할법원"),
    (r"예뻐|미용|하얗게", "미용 라미네이트"),
    (r"따로말", "별도의 신청"),
]


def expand_query(q):
    qn = q.replace(" ", "")
    extra = [term for pat, term in SYNONYMS if re.search(pat, qn)]
    return q + (" " + " ".join(extra) if extra else "")


def select_diverse(ranked, chunks, max_overlap, k=TOP_K):
    """순위대로 고르되, 이미 고른 윈도우와 같은 조에서 많이 겹치는 윈도우는 건너뜀 (Hit@5 다양성 확보)."""
    picked = []
    for i in ranked:
        c = chunks[i]
        s, e = c.get("start", 0), c.get("start", 0) + len(c["text"])
        dup = False
        for j in picked:
            p = chunks[j]
            if p.get("unit") != c.get("unit") or p["section"] != c["section"]:
                continue
            ps, pe = p.get("start", 0), p.get("start", 0) + len(p["text"])
            inter = max(0, min(e, pe) - max(s, ps))
            if inter / max(1, min(e - s, pe - ps)) > max_overlap:
                dup = True
                break
        if not dup:
            picked.append(i)
        if len(picked) == k:
            break
    return picked


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--other-w", type=float, default=0.35, help="특약명 지정 시 다른 섹션 가중치")
    ap.add_argument("--rider-w", type=float, default=0.8, help="특약명 미지정 시 특약 섹션 가중치")
    ap.add_argument("--guide-w", type=float, default=1.0, help="안내자료 가중치(안내 관련 질문 제외)")
    ap.add_argument("--n-cand", type=int, default=N_CAND)
    ap.add_argument("--double-sigmoid", action="store_true", help="(구버전 재현용) 리랭커 점수에 sigmoid 한 번 더")
    ap.add_argument("--cand-mode", choices=["rrf", "union"], default="union",
                    help="rrf: RRF 상위 n개 / union: BM25 상위 n/2 ∪ Dense 상위 n/2 ∪ RRF 상위 n")
    ap.add_argument("--final", choices=["rerank", "fuse"], default="rerank",
                    help="rerank: 리랭커점수×가중치 / fuse: 리랭커·BM25·Dense 순위 RRF")
    ap.add_argument("--rerank-w", type=float, default=2.0, help="fuse 모드에서 리랭커 순위 가중치")
    ap.add_argument("--expand", action="store_true", help="구어체 질의 확장(BM25/Dense)")
    ap.add_argument("--rerank-model", default=RERANK_MODEL, help="리랭커 모델 (Hugging Face 이름)")
    ap.add_argument("--dense-alpha", type=float, default=0.0, help="리랭커 점수에 더할 임베딩 유사도 비중 (0이면 끔)")
    ap.add_argument("--generic-rider", action=argparse.BooleanOptionalAction, default=True, help="'특약'만 언급한 질문은 특약 섹션 우대")
    ap.add_argument("--generic-main-w", type=float, default=0.8, help="--generic-rider 시 주계약 가중치")
    ap.add_argument("--max-overlap", type=float, default=0.5,
                    help="같은 조의 윈도우끼리 겹치는 비율이 이 값을 넘으면 상위 5개에서 제외 (1이면 끔)")
    ap.add_argument("--head-beta", type=float, default=0.0,
                    help="윈도우 첫 문장만 따로 리랭킹한 점수의 비중 (정답 문장이 윈도우 앞쪽에서 시작하는 윈도우 우대, 0이면 끔)")
    ap.add_argument("--head-top", type=int, default=15, help="첫 문장 점수를 계산할 상위 윈도우 수")
    ap.add_argument("--top-k", type=int, default=TOP_K, help="출력할 passage 수 (LLM 리랭킹용 후보를 뽑을 땐 10 등)")
    ap.add_argument("--out", default=OUT)
    return ap.parse_known_args()[0]  # --chunks= 등 다른 인자는 무시


HEAD_BOUND = re.compile(r"(?<=다\.)|(?<=[.。])\s|\n|\s(?=[②-⑳])|\s(?=\d+\.\s?[가-힣])")


def head_text(text, min_len=40, max_len=250):
    """윈도우의 첫 문장(또는 첫 항). 너무 짧으면 다음 경계까지 이어 붙임."""
    for m in HEAD_BOUND.finditer(text):
        if m.end() >= min_len:
            return text[:min(m.end(), max_len)].strip()
    return text[:max_len].strip()


def md5(*parts):
    return hashlib.md5("\x1f".join(parts).encode("utf-8")).hexdigest()


def load_embeddings(docs, questions, device):
    """문서/질문 임베딩을 cache/에 저장해 재사용 (청크가 바뀌면 자동으로 다시 계산)."""
    os.makedirs("cache", exist_ok=True)
    key = md5(EMB_MODEL, *docs)
    dpath, qpath = f"cache/emb_docs_{key}.npy", f"cache/emb_q_{md5(EMB_MODEL, *questions)}.npy"
    if os.path.exists(dpath) and os.path.exists(qpath):
        return np.load(dpath), np.load(qpath)
    emb = SentenceTransformer(EMB_MODEL, device=device, model_kwargs={"torch_dtype": torch.float16})
    D = emb.encode(docs, batch_size=16, normalize_embeddings=True, show_progress_bar=True)
    Q = emb.encode(questions, batch_size=32, normalize_embeddings=True)
    np.save(dpath, D)
    np.save(qpath, Q)
    del emb
    torch.cuda.empty_cache()
    return D, Q


class RerankCache:
    """(질문, 문서) 쌍의 리랭커 점수 캐시. 가중치 실험 시 재계산 없이 재사용."""
    path = "cache/rerank.json"

    def __init__(self, device, model_name=RERANK_MODEL):
        self.device = device
        self.model_name = model_name
        self.model = None
        self.store = json.load(open(self.path, encoding="utf-8")) if os.path.exists(self.path) else {}

    def scores(self, q, texts):
        keys = [md5(self.model_name, q, t) for t in texts]  # 모델별로 따로 캐시
        todo = [i for i, k in enumerate(keys) if k not in self.store]
        if todo:
            if self.model is None:
                self.model = CrossEncoder(self.model_name, device=self.device, max_length=1024,
                                          trust_remote_code=self.model_name.startswith("Alibaba-NLP/"),
                                          model_kwargs={"torch_dtype": torch.float16})
            # CrossEncoder.predict는 이미 sigmoid가 적용된 0~1 점수를 돌려줌
            out = self.model.predict([(q, texts[i]) for i in todo], batch_size=8)
            for i, v in zip(todo, out):
                self.store[keys[i]] = float(v)
        return np.array([self.store[k] for k in keys])

    def save(self):
        json.dump(self.store, open(self.path, "w", encoding="utf-8"))


def main():
    args = parse_args()
    chunks = json.load(open(CHUNKS, encoding="utf-8"))
    questions = json.load(open(QUESTIONS, encoding="utf-8"))["results"]
    docs = [f"[{c['section']}] {c['title']}\n{c['text']}" for c in chunks]
    sections = [c["section"] for c in chunks]

    bm25 = BM25Okapi([tokenize(d) for d in docs])
    device = "cuda" if torch.cuda.is_available() else "cpu"
    search_q = [expand_query(q["question"]) if args.expand else q["question"] for q in questions]
    D, Q = load_embeddings(docs, search_q, device)
    # --rerank-model 에 쉼표로 여러 모델을 주면 점수 평균(앙상블). 캐시 파일은 공유하므로 한 객체로 저장
    rerank_models = [m.strip() for m in args.rerank_model.split(",")]
    reranker = RerankCache(device, rerank_models[0])
    extra_rerankers = []
    for m in rerank_models[1:]:
        r = RerankCache(device, m)
        r.store = reranker.store
        extra_rerankers.append(r)

    results, debug = [], []
    for qi, q in enumerate(questions):
        text = q["question"]
        routes = route(text)
        w = np.array([section_weight(routes, s, text, args) for s in sections])

        # 1) 후보 검색 (확장 질의 사용)
        bm = bm25.get_scores(tokenize(search_q[qi])) * w
        de = (D @ Q[qi]) * w
        bo, do = np.argsort(-bm)[:100], np.argsort(-de)[:100]
        fused = rrf([bo, do])
        cand = sorted(fused, key=fused.get, reverse=True)[:args.n_cand]
        if args.cand_mode == "union":
            half = args.n_cand // 2
            for i in list(bo[:half]) + list(do[:half]):
                if i not in cand:
                    cand.append(int(i))

        # 2) 리랭킹 (원 질문 사용)
        rr = reranker.scores(text, [docs[i] for i in cand])
        if extra_rerankers:
            rr = np.mean([rr] + [r.scores(text, [docs[i] for i in cand]) for r in extra_rerankers], axis=0)
        if args.double_sigmoid:
            rr = 1 / (1 + np.exp(-rr))
        if args.dense_alpha > 0:
            # 리랭커가 확신이 없을 때(점수가 모두 낮을 때)만 의미가 생기도록 임베딩 유사도를 작게 더함
            ds = np.array([D[i] @ Q[qi] for i in cand])
            ds = (ds - ds.min()) / (ds.max() - ds.min() + 1e-9)   # 후보 안에서 0~1 정규화
            rr = rr + args.dense_alpha * ds
        final = rr * np.array([w[i] for i in cand])
        if args.final == "fuse":
            # 리랭커가 확신이 낮을 때를 대비해 리랭커·BM25·Dense 순위를 함께 반영
            rr_order = [cand[j] for j in np.argsort(-final)]
            bo_c = [i for i in bo if i in set(cand)]
            do_c = [i for i in do if i in set(cand)]
            fs = rrf([rr_order, bo_c, do_c], weights=[args.rerank_w, 1.0, 1.0])
            final = np.array([fs.get(i, 0.0) for i in cand])
        ranked = [cand[j] for j in np.argsort(-final)]
        if args.head_beta > 0:
            # 상위 윈도우마다 첫 문장만 리랭킹 -> 정답 문장이 윈도우 앞부분(500자 안)에 통째로 들어간 윈도우를 위로
            top = ranked[:args.head_top]
            heads = [f"[{chunks[i]['section']}] {chunks[i]['title']}\n{head_text(chunks[i]['text'])}" for i in top]
            hs = reranker.scores(text, heads)
            if extra_rerankers:
                hs = np.mean([hs] + [r.scores(text, heads) for r in extra_rerankers], axis=0)
            pos = {i: j for j, i in enumerate(cand)}
            for i, h in zip(top, hs):
                final[pos[i]] = final[pos[i]] + args.head_beta * h * w[i]
            ranked = [cand[j] for j in np.argsort(-final)]
        order = (select_diverse(ranked, chunks, args.max_overlap, args.top_k) if args.max_overlap < 1
                 else ranked[:args.top_k])

        results.append({"id": q["id"], "question": text,
                        "contexts": [chunks[i]["text"] for i in order]})
        debug.append({"id": q["id"], "question": text, "routes": routes,
                      "top": [{"chunk": chunks[i]["id"], "section": sections[i],
                               "title": chunks[i]["title"], "pages": chunks[i]["pages"],
                               "score": round(float(final[cand.index(i)]), 4)} for i in order]})
    reranker.save()

    json.dump({"results": results}, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(debug, open("debug_top.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", args.out)


if __name__ == "__main__":
    main()

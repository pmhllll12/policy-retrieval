"""검증셋 질문별로 정답 passage가 각 단계(BM25/Dense/후보/최종)에서 몇 위인지 추적.
정답 판정은 대회 채점 방식(evaluate.coverage >= 0.7)을 그대로 사용.

python diagnose.py [all|random|hard|holdout] [retrieve.py 인자...]
"""
import json
import sys

import numpy as np
import torch
from rank_bm25 import BM25Okapi

import evaluate as E
import retrieve as R

sys.stdout.reconfigure(encoding="utf-8")

only = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "all"
sys.argv = [sys.argv[0]] + [a for a in sys.argv[1:] if a.startswith("--")]
args = R.parse_args()

chunks = json.load(open(R.CHUNKS, encoding="utf-8"))
qs = {q["id"]: q["question"] for q in json.load(open(R.QUESTIONS, encoding="utf-8"))["results"]}
qids = list(qs)
gold = json.load(open("gold.json", encoding="utf-8")) + json.load(open("gold_holdout.json", encoding="utf-8"))
docs = [f"[{c['section']}] {c['title']}\n{c['text']}" for c in chunks]
texts = [c["text"] for c in chunks]
sections = [c["section"] for c in chunks]
bm25 = BM25Okapi([R.tokenize(d) for d in docs])
D, Q = R.load_embeddings(docs, [qs[i] for i in qids], "cuda" if torch.cuda.is_available() else "cpu")
rc = R.RerankCache("cuda", args.rerank_model)

stage_fail = {"후보 단계 탈락": [], "리랭커 순위": [], "1위": []}
for g in gold:
    if only != "all" and g.get("set", "random") != only:
        continue
    q = qs[g["id"]]
    evid = [E.expand_to_sentence(s, texts) for s in g["snippets"]]
    golds = {i for i, t in enumerate(texts) if max(E.coverage(e, t) for e in evid) >= E.THRESHOLD}
    routes = R.route(q)
    w = np.array([R.section_weight(routes, s, q, args) for s in sections])
    bm = bm25.get_scores(R.tokenize(q)) * w
    de = (D @ Q[qids.index(g["id"])]) * w
    bo, do = [int(i) for i in np.argsort(-bm)], [int(i) for i in np.argsort(-de)]
    fused = R.rrf([bo[:100], do[:100]])
    cand = sorted(fused, key=fused.get, reverse=True)[:args.n_cand]
    if args.cand_mode == "union":
        for i in bo[:args.n_cand // 2] + do[:args.n_cand // 2]:
            if i not in cand:
                cand.append(i)
    rr = rc.scores(q, [docs[i] for i in cand])
    final = rr * np.array([w[i] for i in cand])
    fo = [cand[j] for j in np.argsort(-final)]

    def best(order):
        return min((order.index(i) + 1 for i in golds if i in order), default=None)

    fr = best(fo)
    key = "1위" if fr == 1 else ("후보 단계 탈락" if fr is None else "리랭커 순위")
    stage_fail[key].append(g["id"])
    if fr == 1:
        continue
    print(f"{g['id']} [{g.get('set', 'random')}] 최종 {fr} | BM25 {best(bo)} | Dense {best(do)} | 후보 {len(cand)}개 중 {best(cand)} "
          f"| 정답 passage {len(golds)}개 | 라우팅 {[r[:10] for r in routes]}")
    print(f"     질문: {q}")
    top = fo[0]
    print(f"     1위 : {sections[top][:16]} | {chunks[top]['title'][:34]} | rr={rr[cand.index(top)]:.3f} w={w[top]}")
    if golds & set(cand):
        gi = min(golds & set(cand), key=fo.index)
        print(f"     정답: {sections[gi][:16]} | {chunks[gi]['title'][:34]} | rr={rr[cand.index(gi)]:.3f} w={w[gi]}")
    else:
        gi = min(golds, key=lambda i: min(bo.index(i), do.index(i))) if golds else None
        if gi is not None:
            print(f"     정답(후보 밖): {sections[gi][:16]} | {chunks[gi]['title'][:34]}")
rc.save()
print("\n=== 요약 ===")
for k, v in stage_fail.items():
    print(f"{k}: {len(v)}개 {v if k != '1위' else ''}")

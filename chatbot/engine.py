"""챗봇용 검색 엔진: 대회에서 만든 retrieve.py 파이프라인을 '질문 1개씩' 부를 수 있게 감싼 것.

BM25(문자 bigram) + Dense(bge-m3) -> union 후보 -> ko-reranker 재정렬 -> 섹션 가중치 -> 중복 윈도우 제거.
retrieve.py 의 함수/상수를 그대로 가져다 써서 대회 설정(--expand, 기본 가중치)과 같은 결과를 낸다.
"""
import json
import os
import sys
from types import SimpleNamespace

import numpy as np
import torch
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import retrieve as R  # noqa: E402  (tokenize, route, section_weight, expand_query, rrf, select_diverse, RerankCache)

# 대회 최종 설정 (retrieve.py 기본값 + --expand)
DEFAULT_ARGS = SimpleNamespace(other_w=0.35, rider_w=0.8, guide_w=1.0, generic_rider=True,
                               generic_main_w=0.8, n_cand=40, max_overlap=0.5)


class PolicyRetriever:
    def __init__(self, chunks_path=None, units_path=None, device=None):
        chunks_path = chunks_path or os.path.join(ROOT, "chunks.json")
        units_path = units_path or os.path.join(ROOT, "units.json")
        self.chunks = json.load(open(chunks_path, encoding="utf-8"))
        self.by_id = {c["id"]: c for c in self.chunks}
        self.units = {u["unit"]: u for u in json.load(open(units_path, encoding="utf-8"))}
        self.docs = [f"[{c['section']}] {c['title']}\n{c['text']}" for c in self.chunks]
        self.sections = [c["section"] for c in self.chunks]
        self.section_names = sorted(set(self.sections))
        self.bm25 = BM25Okapi([R.tokenize(d) for d in self.docs])
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.emb = SentenceTransformer(R.EMB_MODEL, device=self.device,
                                       model_kwargs={"torch_dtype": torch.float16})
        self.D = self._doc_embeddings()
        # 리랭커 점수 캐시는 대회용 cache/rerank.json 과 분리
        R.RerankCache.path = os.path.join(ROOT, "cache", "rerank_chat.json")
        self.reranker = R.RerankCache(self.device, R.RERANK_MODEL)
        self._unsaved = 0

    def _doc_embeddings(self):
        os.makedirs(os.path.join(ROOT, "cache"), exist_ok=True)
        path = os.path.join(ROOT, "cache", f"emb_docs_{R.md5(R.EMB_MODEL, *self.docs)}.npy")
        if os.path.exists(path):
            return np.load(path)
        D = self.emb.encode(self.docs, batch_size=16, normalize_embeddings=True, show_progress_bar=True)
        np.save(path, D)
        return D

    def search(self, query, section=None, top_k=5):
        """query: 검색 문장, section: 섹션 이름(제한) 또는 None(질문 속 특약명으로 자동 라우팅)."""
        args = DEFAULT_ARGS
        routes = [section] if section in self.section_names else R.route(query)
        w = np.array([R.section_weight(routes, s, query, args) for s in self.sections])
        sq = R.expand_query(query)
        q_emb = self.emb.encode([sq], normalize_embeddings=True)[0]

        bm = self.bm25.get_scores(R.tokenize(sq)) * w
        de = (self.D @ q_emb) * w
        bo, do = np.argsort(-bm)[:100], np.argsort(-de)[:100]
        fused = R.rrf([bo, do])
        cand = sorted(fused, key=fused.get, reverse=True)[:args.n_cand]
        half = args.n_cand // 2
        for i in list(bo[:half]) + list(do[:half]):
            if i not in cand:
                cand.append(int(i))

        rr = self.reranker.scores(query, [self.docs[i] for i in cand])
        final = rr * np.array([w[i] for i in cand])
        ranked = [cand[j] for j in np.argsort(-final)]
        order = R.select_diverse(ranked, self.chunks, args.max_overlap, top_k)
        self._unsaved += 1
        if self._unsaved >= 10:
            self.save()
        score = {cand[j]: float(final[j]) for j in range(len(cand))}
        return [{**self.chunks[i], "score": round(score[i], 4)} for i in order]

    def read_clause(self, chunk_id, max_chars=4000):
        """청크가 속한 조항(unit) 전체 원문. 윈도우가 잘려 답이 앞뒤에 걸친 경우 확인용."""
        c = self.by_id.get(chunk_id)
        if c is None:
            return None
        u = self.units[c["unit"]]
        text = u["text"]
        if len(text) > max_chars:
            # 길면 해당 청크 위치 주변만
            s = max(0, c.get("start", 0) - max_chars // 3)
            text = ("…" if s else "") + text[s:s + max_chars] + "…"
        return {"chunk_id": chunk_id, "section": u["section"], "title": u["title"], "text": text}

    def save(self):
        self.reranker.save()
        self._unsaved = 0

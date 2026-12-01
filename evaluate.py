"""검증셋으로 제출 파일 평가 (대회 채점 방식 재현): python evaluate.py [submission.json] [--gold=gold.json] [--quiet] [--loose]

대회 채점 방식:
- passage는 앞 500자만 반영
- passage와 정답 근거를 NFKC 정규화 -> 공백·문장부호 제거 -> 글자 bigram
- 정답 근거 bigram 중 passage에 들어 있는 비율(중복 개수 반영) >= 0.7 이면 hit
- MRR@5 / Hit@1 / Hit@5

정답 근거: gold의 snippet(핵심 구절)을 청크 원문에서 '문장 단위'로 넓혀서 사용
(실제 정답 근거는 문장 단위이므로 짧은 구절보다 엄격하게 평가하기 위함).
--loose 를 주면 넓히지 않고 snippet 그대로 사용.
"""
import json
import re
import sys
import unicodedata
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")

PASSAGE_LIMIT = 500
THRESHOLD = 0.7


def grader_norm(s):
    s = unicodedata.normalize("NFKC", s)
    return "".join(ch for ch in s if not ch.isspace() and not unicodedata.category(ch).startswith("P"))


def bigrams(s):
    return Counter(s[i:i + 2] for i in range(len(s) - 1))


def coverage(gold_text, passage):
    g = bigrams(grader_norm(gold_text))
    p = bigrams(grader_norm(passage[:PASSAGE_LIMIT]))
    total = sum(g.values())
    return sum(min(c, p[b]) for b, c in g.items()) / total if total else 0.0


def nospace(s):
    return re.sub(r"\s+", "", s)


def expand_to_sentence(snippet, chunk_texts):
    """snippet을 포함하는 청크에서 그 문장 전체(앞뒤 문장 경계까지)를 잘라 정답 근거로 쓴다."""
    sn = nospace(snippet)
    for t in chunk_texts:
        tn = nospace(t)
        i = tn.find(sn)
        if i < 0:
            continue
        # 문장 경계: 마침표 뒤 / 항·호 번호 앞
        start = max(tn.rfind(".", 0, i) + 1, 0)
        for m in re.finditer(r"[①-⑳]|\d+\.(?=[가-힣])|[가-하]\.(?=[가-힣])", tn[:i]):
            start = max(start, m.start())
        end = tn.find(".", i + len(sn))
        end = len(tn) if end < 0 else end + 1
        return tn[start:end]
    return snippet


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    sub_path = args[0] if args else "submission.json"
    GOLD = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--gold=")), "gold.json")
    gold = json.load(open(GOLD, encoding="utf-8"))
    sub = {r["id"]: r for r in json.load(open(sub_path, encoding="utf-8"))["results"]}
    chunk_texts = [u["text"] for u in json.load(open("units.json", encoding="utf-8"))]  # 정답 문장은 조 원문에서 잡음
    loose = "--loose" in sys.argv
    try:
        debug = {d["id"]: d for d in json.load(open("debug_top.json", encoding="utf-8"))}
    except FileNotFoundError:
        debug = {}

    ranks, details = {}, []
    for g in gold:
        evid = g["snippets"] if loose else [expand_to_sentence(s, chunk_texts) for s in g["snippets"]]
        ctxs = sub[g["id"]]["contexts"][:5]
        covs = [max(coverage(e, c) for e in evid) for c in ctxs]
        rank = next((i + 1 for i, v in enumerate(covs) if v >= THRESHOLD), None)
        ranks[g["id"]] = rank
        details.append((g, rank, covs, evid))

    def summary(ids, label):
        m = len(ids)
        h1 = sum(ranks[i] == 1 for i in ids) / m
        h5 = sum(ranks[i] is not None for i in ids) / m
        rr = sum(1 / ranks[i] for i in ids if ranks[i]) / m
        print(f"{label} {m:2d}개 | MRR@5 {rr:.3f} | Hit@1 {h1:.3f} | Hit@5 {h5:.3f}")

    summary([g["id"] for g in gold], "전체  ")
    for name in ("random", "hard", "holdout", "disagree"):
        ids = [g["id"] for g in gold if g.get("set", "random") == name]
        if ids:
            summary(ids, f"  └ {name:7s}")
    if "--quiet" in sys.argv:
        sys.exit()
    print("\n--- 1위가 아닌 질문 (cov = passage별 coverage) ---")
    for g, rank, covs, evid in details:
        if rank == 1:
            continue
        print(f"{g['id']} [{f'{rank}위' if rank else '실패'}] {sub[g['id']]['question'][:55]}")
        print(f"    정답: {g['note']}  (근거 {len(grader_norm(evid[0]))}자)")
        print(f"    cov: {[round(v, 2) for v in covs]}")
        for t in debug.get(g["id"], {}).get("top", [])[:2]:
            print(f"    검색: {t['section'][:20]} | {t['title'][:40]}")

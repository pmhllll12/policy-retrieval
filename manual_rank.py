"""Claude Code 세션에서 직접(수동) LLM 리랭킹을 하기 위한 도구.

  python manual_rank.py show q001,q002        # 후보 10개를 읽기 좋게 출력
  python manual_rank.py show --batch=0 --size=10 [--gold]   # 순서대로 N개씩 (--gold: 검증셋 문항만)
  python manual_rank.py todo [--gold]          # 아직 순위를 안 매긴 문항 수
  python manual_rank.py apply [--out=submission_manual.json]   # 순위를 cand10.json에 적용

순위는 cache/manual_rank.json 에 {id: [후보번호, ...]} 로 저장 (앞 5개가 제출 순서).
"""
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

CAND = "cand10.json"
META = "cand10_meta.json"
RANKS = "cache/manual_rank.json"


def load():
    cand = json.load(open(CAND, encoding="utf-8"))["results"]
    meta = {d["id"]: d["top"] for d in json.load(open(META, encoding="utf-8"))}
    ranks = json.load(open(RANKS, encoding="utf-8")) if os.path.exists(RANKS) else {}
    return cand, meta, ranks


def gold_ids():
    g = json.load(open("gold.json", encoding="utf-8")) + json.load(open("gold_holdout.json", encoding="utf-8"))
    return [x["id"] for x in g]


def pick(cand, ranks, argv):
    ids = [a for a in argv if not a.startswith("--")]
    if ids:
        want = ids[0].split(",")
        return [r for r in cand if r["id"] in want]
    pool = cand
    if "--gold" in argv:
        gs = set(gold_ids())
        pool = [r for r in cand if r["id"] in gs]
    if "--pending" in argv:
        pool = [r for r in pool if r["id"] not in ranks]
    size = int(next((a.split("=")[1] for a in argv if a.startswith("--size=")), 10))
    b = int(next((a.split("=")[1] for a in argv if a.startswith("--batch=")), 0))
    return pool[b * size:(b + 1) * size]


def show(rows, meta):
    for r in rows:
        print(f"##### {r['id']} | {r['question']}")
        for i, c in enumerate(r["contexts"]):
            m = meta[r["id"]][i]
            print(f"[{i}] <{m['section'][:14]}|{m['title'][:30]}> {re.sub(r'\s+', ' ', c)}")
        print()


def main():
    cmd = sys.argv[1]
    argv = sys.argv[2:]
    cand, meta, ranks = load()
    if cmd == "show":
        show(pick(cand, ranks, argv), meta)
    elif cmd == "todo":
        pool = cand
        if "--gold" in argv:
            gs = set(gold_ids())
            pool = [r for r in cand if r["id"] in gs]
        print(f"남은 문항 {sum(r['id'] not in ranks for r in pool)} / {len(pool)}")
    elif cmd == "apply":
        out_path = next((a.split("=", 1)[1] for a in argv if a.startswith("--out=")), "submission_manual.json")
        chunks = {c["id"]: c["text"] for c in json.load(open("chunks.json", encoding="utf-8"))}
        # "x12" = exp/cand20.json 의 12번 후보(11~20위 후보를 넣을 때)
        if os.path.exists("exp/cand20.json"):
            for r20 in json.load(open("exp/cand20.json", encoding="utf-8"))["results"]:
                for j, t in enumerate(r20["contexts"]):
                    chunks[f"x{j}@{r20['id']}"] = t
        out = []
        for r in cand:
            order = ranks.get(r["id"], [])
            # 정수 = 후보 번호, "c00265" 같은 문자열 = chunks.json 청크를 직접 삽입
            order = [i for i in order if isinstance(i, str) or 0 <= i < len(r["contexts"])]
            order += [i for i in range(len(r["contexts"])) if i not in order]
            def get(i):
                if isinstance(i, int):
                    return r["contexts"][i]
                return chunks[f"{i}@{r['id']}" if i.startswith("x") else i][:500]
            ctxs = [get(i) for i in order]
            out.append({"id": r["id"], "question": r["question"], "contexts": ctxs[:5]})
        json.dump({"results": out}, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("saved", out_path, f"(순위 매긴 문항 {sum(r['id'] in ranks for r in cand)}/{len(cand)})")
    elif cmd == "grep":
        # python manual_rank.py grep "15일 이내" "특별부활"   (모든 단어를 포함하는 청크)
        for c in json.load(open("chunks.json", encoding="utf-8")):
            if all(w in c["text"] for w in argv):
                print(f"[{c['id']}] <{c['section'][:14]}|{c['title'][:30]}> {re.sub(r'\s+', ' ', c['text'])}\n")
    elif cmd == "ins":
        # python manual_rank.py ins "q195:2:c01358;q018:1:x14"  (문항:넣을 위치(1부터):토큰) 기존 순서 유지
        cmap = {r["id"]: r for r in cand}
        for part in argv[0].split(";"):
            if not part.strip():
                continue
            qid, pos, tok = [x.strip() for x in part.split(":")]
            cur = ranks.get(qid) or list(range(len(cmap[qid]["contexts"])))
            cur = [x for x in cur if x != tok]
            cur.insert(int(pos) - 1, tok)
            ranks[qid] = cur
        json.dump(ranks, open(RANKS, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        print("저장:", len(ranks), "문항")
    elif cmd == "add":
        # python manual_rank.py add "q001:3,0,1,2,4;q002:..."
        for part in argv[0].split(";"):
            if not part.strip():
                continue
            qid, seq = part.split(":")
            ranks[qid.strip()] = [x.strip() if x.strip()[0] in "cx" else int(x)
                                  for x in seq.split(",") if x.strip()]
        os.makedirs("cache", exist_ok=True)
        json.dump(ranks, open(RANKS, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        print("저장:", len(ranks), "문항")


if __name__ == "__main__":
    main()

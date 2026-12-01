"""검증셋(52) + 홀드아웃(15) 합산 점수를 한 줄로: python score_all.py 파일..."""
import json, sys
import evaluate as E
sys.stdout.reconfigure(encoding="utf-8")
gold = json.load(open("gold.json", encoding="utf-8")) + json.load(open("gold_holdout.json", encoding="utf-8"))
texts = [u["text"] for u in json.load(open("units.json", encoding="utf-8"))]
evid = {g["id"]: [E.expand_to_sentence(s, texts) for s in g["snippets"]] for g in gold}
for path in sys.argv[1:]:
    sub = {r["id"]: r["contexts"] for r in json.load(open(path, encoding="utf-8"))["results"]}
    rows = {}
    for g in gold:
        covs = [max(E.coverage(e, c) for e in evid[g["id"]]) for c in sub[g["id"]][:5]]
        rows[g["id"]] = (g.get("set", "random"), next((i + 1 for i, v in enumerate(covs) if v >= 0.7), None))
    def s(ids):
        r = [rows[i][1] for i in ids]; n = len(r)
        return f"MRR {sum(1/x for x in r if x)/n:.3f} H1 {sum(x == 1 for x in r)/n:.3f} H5 {sum(x is not None for x in r)/n:.3f}"
    allids = list(rows)
    ho = [i for i in rows if rows[i][0] == "holdout"]
    print(f"{path:38s} | 전체67 {s(allids)} | 홀드아웃 {s(ho)}")

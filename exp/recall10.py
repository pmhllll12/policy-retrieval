import json, sys, evaluate as E
sys.stdout.reconfigure(encoding="utf-8")
gold = json.load(open("gold.json",encoding="utf-8"))+json.load(open("gold_holdout.json",encoding="utf-8"))
texts=[u["text"] for u in json.load(open("units.json",encoding="utf-8"))]
sub={r["id"]:r["contexts"] for r in json.load(open("cand10.json",encoding="utf-8"))["results"]}
miss=[]
for g in gold:
    ev=[E.expand_to_sentence(s,texts) for s in g["snippets"]]
    covs=[max(E.coverage(e,c) for e in ev) for c in sub[g["id"]]]
    if not any(v>=0.7 for v in covs): miss.append(g["id"])
print("67문항 중 top10 안에 정답:", 67-len(miss), "| 없음:", miss)

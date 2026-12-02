import json, sys, evaluate as E
sys.stdout.reconfigure(encoding="utf-8")
meta={d["id"]:d["top"] for d in json.load(open("cand10_meta.json",encoding="utf-8"))}
gold = json.load(open("gold.json",encoding="utf-8"))+json.load(open("gold_holdout.json",encoding="utf-8"))
texts=[u["text"] for u in json.load(open("units.json",encoding="utf-8"))]
sub={r["id"]:r["contexts"] for r in json.load(open("cand10.json",encoding="utf-8"))["results"]}
rank={}
for g in gold:
    ev=[E.expand_to_sentence(s,texts) for s in g["snippets"]]
    covs=[max(E.coverage(e,c) for e in ev) for c in sub[g["id"]]]
    rank[g["id"]]=next((i+1 for i,v in enumerate(covs) if v>=0.7),None)
def unc(t, lo, mg):
    s=[x["score"] for x in t]; return s[0]<lo or (s[0]-s[1])<mg
for lo,mg in [(0.5,0.05),(0.5,0.1),(0.7,0.1),(0.9,0.2),(0.95,0.3)]:
    U=[q for q in meta if unc(meta[q],lo,mg)]
    gu=[g for g in rank if g in U]
    miss=[g for g in rank if rank[g]!=1]
    print(f"lo={lo} mg={mg}: 불확실 {len(U)}/250 | 검증셋 오답 {len(miss)}개 중 포함 {sum(m in U for m in miss)} | 검증셋 불확실 {len(gu)}")

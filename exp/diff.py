import json, sys, evaluate as E
sys.stdout.reconfigure(encoding="utf-8")
gold = json.load(open("gold.json",encoding="utf-8"))+json.load(open("gold_holdout.json",encoding="utf-8"))
texts=[u["text"] for u in json.load(open("units.json",encoding="utf-8"))]
def ranks(p):
    sub={r["id"]:r["contexts"] for r in json.load(open(p,encoding="utf-8"))["results"]}
    out={}
    for g in gold:
        ev=[E.expand_to_sentence(s,texts) for s in g["snippets"]]
        covs=[max(E.coverage(e,c) for e in ev) for c in sub[g["id"]][:5]]
        out[g["id"]]=next((i+1 for i,v in enumerate(covs) if v>=0.7),None)
    return out
a,b=ranks(sys.argv[1]),ranks(sys.argv[2])
for k in a:
    if a[k]!=b[k]: print(k,a[k],"->",b[k])

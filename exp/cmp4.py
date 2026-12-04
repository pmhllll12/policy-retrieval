import json,sys
sys.argv=[sys.argv[0]]
from evaluate import coverage, expand_to_sentence
ch=[u["text"] for u in json.load(open("units.json",encoding="utf-8"))]
g={x["id"]:x for x in json.load(open("gold.json",encoding="utf-8"))+json.load(open("gold_holdout.json",encoding="utf-8"))}
A={x["id"]:x for x in json.load(open("submission_manual165.json",encoding="utf-8"))["results"]}
B={x["id"]:x for x in json.load(open("submission_manual_all.json",encoding="utf-8"))["results"]}
for i in ["q032","q097","q166","q214"]:
    ev=[expand_to_sentence(s,ch) for s in g[i]["snippets"]]
    f=lambda S:[round(max(coverage(e,c) for e in ev),2) for c in S[i]["contexts"]]
    print(i,"OLD",f(A),"NEW",f(B))

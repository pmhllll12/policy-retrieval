import json,re,sys
sys.stdout.reconfigure(encoding="utf-8")
cand={r["id"]:r for r in json.load(open("cand10.json",encoding="utf-8"))["results"]}
meta={d["id"]:d["top"] for d in json.load(open("cand10_meta.json",encoding="utf-8"))}
for q in sys.argv[1].split(","):
    r=cand[q];print(f"##### {q} | {r['question']}")
    for i,c in enumerate(r["contexts"]):
        m=meta[q][i];h=f"[{i}] <{m['section'][:12]}|{m['title'][:24]}>"
        print(h, re.sub(r"\s+"," ",c)[:170] if i<5 else "")
    print()

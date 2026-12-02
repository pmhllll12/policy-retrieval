"""python exp/brief20.py ids  : 현재 제출 상위3(요약) + 11~20위 후보(요약)
python exp/brief20.py --order : 1위 점수 낮은 순 문항 목록"""
import json,re,sys
sys.stdout.reconfigure(encoding="utf-8")
c20={r["id"]:r for r in json.load(open("exp/cand20.json",encoding="utf-8"))["results"]}
m20={d["id"]:d["top"] for d in json.load(open("exp/cand20_meta.json",encoding="utf-8"))}
sub={r["id"]:r for r in json.load(open("submission_manual_all.json",encoding="utf-8"))["results"]}
s=lambda t,n:re.sub(r"\s+"," ",t)[:n]
if sys.argv[1]=="--order":
    ids=sorted(m20,key=lambda k:m20[k][0]["score"])
    print(",".join(ids)); sys.exit()
for q in sys.argv[1].split(","):
    print(f"##### {q} | {c20[q]['question']}")
    for i,t in enumerate(sub[q]["contexts"][:3]): print(f"  now{i+1}: {s(t,140)}")
    for j in range(10,min(20,len(c20[q]["contexts"]))):
        m=m20[q][j]; print(f"  [x{j}] <{m['section'][:12]}|{m['title'][:22]}> {s(c20[q]['contexts'][j],150)}")
    print()

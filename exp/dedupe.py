"""제출 파일의 상위 5개에서 거의 같은 문단(서로 bigram 커버리지 >= TH)을 빼고 cand10 후보로 채운다.
python exp/dedupe.py in.json out.json [TH]"""
import json, sys
sys.path.insert(0, ".")
src, dst = sys.argv[1], sys.argv[2]
TH = float(sys.argv[3]) if len(sys.argv) > 3 else 0.9
sys.argv = sys.argv[:1]
from evaluate import coverage
sub = json.load(open(src, encoding="utf-8"))["results"]
cand = {r["id"]: r["contexts"] for r in json.load(open("cand10.json", encoding="utf-8"))["results"]}
def dup(a, b): return min(coverage(a, b), coverage(b, a)) >= TH
changed = 0
for r in sub:
    pool = r["contexts"] + [c for c in cand[r["id"]] if c not in r["contexts"]]
    keep = []
    for c in pool:
        if not any(dup(c, k) for k in keep):
            keep.append(c)
        if len(keep) == 5: break
    if keep != r["contexts"][:5]: changed += 1
    r["contexts"] = keep
json.dump({"results": sub}, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("changed", changed)

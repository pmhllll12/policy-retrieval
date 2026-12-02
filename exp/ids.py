import json
meta={d["id"]:d["top"] for d in json.load(open("cand10_meta.json",encoding="utf-8"))}
gold=[g["id"] for g in json.load(open("gold.json",encoding="utf-8"))+json.load(open("gold_holdout.json",encoding="utf-8"))]
done=json.load(open("cache/manual_rank.json",encoding="utf-8"))
def unc(t): s=[x["score"] for x in t]; return s[0]<0.5 or (s[0]-s[1])<0.05
gu=[q for q in gold if unc(meta[q]) and q not in done]
rest=[q for q in meta if unc(meta[q]) and q not in gold and q not in done]
json.dump({"gold":gu,"rest":rest},open("cache/unc_ids.json","w"))
print(len(gu),len(rest)); print(",".join(gu[:8]))

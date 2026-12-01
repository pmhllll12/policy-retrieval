"""정답 근거 찾기 도우미: python find.py 키워드1 [키워드2 ...]
공백 무시하고 모든 키워드를 포함하는 청크를 출력 (섹션/제목/쪽 + 주변 문맥)."""
import json
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
chunks = json.load(open("chunks.json", encoding="utf-8"))


def norm(s):
    return re.sub(r"\s+", "", s)


keys = [norm(k) for k in sys.argv[1:]]
n = 0
for c in chunks:
    t = norm(c["text"])
    if all(k in t for k in keys):
        i = t.index(keys[0])
        print(f"{c['id']} | {c['section'][:22]} | {c['title'][:40]} | p{c['pages'][:4]}")
        print("    ...", t[max(0, i - 60): i + 160], "...")
        n += 1
print(f"[{n} hits]")

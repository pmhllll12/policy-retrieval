"""LLM 리랭킹: retrieve.py가 뽑은 상위 후보(기본 10개)를 Claude가 다시 읽고 순위를 매긴다.

사용:
  python retrieve.py --expand --top-k=10 --out=cand10.json      # 후보 10개
  python llm_rerank.py cand10.json --out=submission_llm.json      # 상위 5개로 재정렬
  python llm_rerank.py cand10.json --limit=20 --model=claude-haiku-5-5   # 일부만 시험

API 키는 환경변수 ANTHROPIC_API_KEY 에서 읽는다 (코드/채팅에 키를 넣지 말 것).
결과는 cache/llm_rerank.json 에 저장되어 같은 (모델, 질문, 후보) 조합은 다시 호출하지 않는다.
"""
import argparse
import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import anthropic

sys.stdout.reconfigure(encoding="utf-8")

CACHE = "cache/llm_rerank.json"

SYSTEM = """너는 보험 약관 검색 결과를 평가하는 심사자다.
사용자 질문과 약관에서 검색된 후보 passage들이 주어진다. 질문은 일상어로 쓰였을 수 있다
(예: '그만두다'=해지, '되살리다'=부활(효력회복), '이익 나눠주는 돈'=배당금).

할 일: 질문에 직접 답하는 문장이 들어 있는 passage를 가장 위로 올려 순위를 매겨라.
- 질문이 특정 특약/주계약/별첨을 가리키면 그 섹션의 passage를 우선한다.
- 같은 조항의 passage가 여럿이면, 답이 되는 문장이 잘리지 않고 통째로 들어 있는 쪽을 위로 올린다.
- 주제만 비슷하고 답 문장이 없는 passage는 아래로 내린다.
가장 관련 있는 passage 번호 5개를 순서대로 답하라."""

SCHEMA = {
    "type": "object",
    "properties": {"ranking": {"type": "array", "items": {"type": "integer"}}},
    "required": ["ranking"],
    "additionalProperties": False,
}


def key_of(model, q, ctxs):
    return hashlib.md5("\x1f".join([model, q, *ctxs]).encode("utf-8")).hexdigest()


def build_prompt(q, ctxs, meta):
    parts = [f"질문: {q}\n"]
    for i, c in enumerate(ctxs):
        head = f" ({meta[i]['section']} | {meta[i]['title']})" if meta else ""
        parts.append(f"[{i}]{head}\n{c}\n")
    return "\n".join(parts)


def ask(client, args, q, ctxs, meta):
    resp = client.beta.messages.create(
        model=args.model,
        max_tokens=4000,
        system=SYSTEM,
        messages=[{"role": "user", "content": build_prompt(q, ctxs, meta)}],
        output_config={"effort": args.effort, "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # 안전 분류기가 거절하면 서버가 다른 모델로 자동 재시도
    )
    if resp.stop_reason == "refusal":
        return None, resp.usage
    text = next((b.text for b in resp.content if b.type == "text"), "")
    ranking = json.loads(text)["ranking"]
    # 범위 밖/중복 번호 제거 후, 빠진 후보는 원래 순서대로 뒤에 붙임
    seen = []
    for i in ranking:
        if 0 <= i < len(ctxs) and i not in seen:
            seen.append(i)
    seen += [i for i in range(len(ctxs)) if i not in seen]
    return seen, resp.usage


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cand", help="retrieve.py --top-k=10 결과 파일")
    ap.add_argument("--out", default="submission_llm.json")
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--effort", default="low", choices=["low", "medium", "high"])
    ap.add_argument("--limit", type=int, default=0, help="앞에서부터 N문항만 (시험용, 0이면 전체)")
    ap.add_argument("--ids", default="", help="쉼표로 구분한 문항 id만 (시험용)")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--debug", default="debug_top.json", help="섹션/제목 표시용 (retrieve.py가 함께 저장)")
    args = ap.parse_args()

    results = json.load(open(args.cand, encoding="utf-8"))["results"]
    try:
        meta = {d["id"]: d["top"] for d in json.load(open(args.debug, encoding="utf-8"))}
    except FileNotFoundError:
        meta = {}
    todo = results
    if args.ids:
        want = set(args.ids.split(","))
        todo = [r for r in results if r["id"] in want]
    elif args.limit:
        todo = results[:args.limit]

    os.makedirs("cache", exist_ok=True)
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    client = anthropic.Anthropic()

    jobs = {}
    for r in todo:
        k = key_of(args.model, r["question"], r["contexts"])
        if k not in cache:
            m = meta.get(r["id"])
            m = m if m and len(m) == len(r["contexts"]) else None
            jobs[k] = (r["question"], r["contexts"], m)
    print(f"{len(todo)}문항 중 새로 호출 {len(jobs)}건 (나머지는 캐시)")

    tin = tout = 0
    failed = 0
    with ThreadPoolExecutor(args.workers) as ex:
        futs = {ex.submit(ask, client, args, *v): k for k, v in jobs.items()}
        for n, f in enumerate(as_completed(futs), 1):
            k = futs[f]
            try:
                order, usage = f.result()
                tin += usage.input_tokens
                tout += usage.output_tokens
                if order is not None:
                    cache[k] = order
                else:
                    failed += 1
            except Exception as e:  # 한 문항 실패는 원래 순서로 대체
                failed += 1
                print("실패:", type(e).__name__, str(e)[:120])
            if n % 25 == 0:
                print(f"  {n}/{len(jobs)}")
                json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    if jobs:
        print(f"토큰: 입력 {tin:,} / 출력 {tout:,}, 실패 {failed}건")

    out = []
    for r in results:
        order = cache.get(key_of(args.model, r["question"], r["contexts"]))
        ctxs = [r["contexts"][i] for i in order] if order else r["contexts"]
        out.append({"id": r["id"], "question": r["question"], "contexts": ctxs[:5]})
    json.dump({"results": out}, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("saved", args.out)


if __name__ == "__main__":
    main()

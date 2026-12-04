"""챗봇 평가.

  python chatbot/eval_chat.py                       # 멀티턴 시나리오(scenarios.json) 평가
  python chatbot/eval_chat.py --single --limit=20   # gold.json 단일턴 질문 평가
  python chatbot/eval_chat.py --tag=effort_low --effort=low   # 설정 바꿔 비교
  python chatbot/eval_chat.py --model=claude-haiku-5-5   # 기본 backend=headless (Claude Code 구독)
  python chatbot/eval_chat.py --backend=api --judge      # API 키 버전 + LLM 심사

턴별 지표
- base_hit   : (LLM 없이) 사용자 발화를 그대로 검색했을 때 상위 5개에 정답 근거가 있는가 → 비교 기준선
- retr_hit   : 챗봇이 도구로 검색한 passage 중에 정답 근거가 있는가 (질의 재작성 효과)
- cite_hit   : 챗봇이 '인용한' passage 중에 정답 근거가 있는가
- cite_valid : 인용 중 원문 검증(exact/approx)을 통과한 비율 (환각 인용 감시)
- type_ok    : 범위 밖/모호 질문에서 answer_type 이 기대값인가
- judge      : (선택) 정답 메모와 비교한 정답성 yes/partial/no, 인용 근거로 뒷받침되는가
결과는 chatbot/eval_results/<tag>.json 에 저장.
"""
import argparse
import json
import os
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)

import anthropic  # noqa: E402

from bot import MODEL, PolicyChatbot  # noqa: E402
from engine import PolicyRetriever  # noqa: E402
from evaluate import THRESHOLD, coverage  # noqa: E402  (대회 채점과 같은 bigram 커버리지)

JUDGE_MODEL = "claude-sonnet-5-5"
JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "correct": {"type": "string", "enum": ["yes", "partial", "no"]},
        "grounded": {"type": "boolean"},
        "reason": {"type": "string"},
    },
    "required": ["correct", "grounded", "reason"],
    "additionalProperties": False,
}
JUDGE_SYSTEM = """너는 보험 약관 상담 챗봇의 답변을 채점한다.
- correct: 정답 메모·정답 근거와 비교해 핵심 내용(숫자, 조건, 예외)이 맞으면 yes, 일부만 맞거나 빠졌으면 partial, 틀리면 no.
- grounded: 답변의 주장이 함께 주어진 '인용 근거' 문장들로 뒷받침되면 true, 근거에 없는 내용을 단정하면 false.
- reason: 한두 문장."""


def hit(ids, snippets, retriever):
    return any(coverage(s, retriever.by_id[i]["text"]) >= THRESHOLD for i in ids if i in retriever.by_id
               for s in snippets)


def judge(client, history, turn, gold):
    cites = "\n".join(f"- ({c.chunk_id}) {c.quote}" for c in turn.citations if c.status in ("exact", "approx"))
    prompt = (f"<이전_대화>\n{history or '(없음)'}\n</이전_대화>\n<질문>{turn.user}</질문>\n"
              f"<정답_메모>{gold['note']}</정답_메모>\n<정답_근거>{' / '.join(gold['snippets'])}</정답_근거>\n"
              f"<챗봇_답변>{turn.answer.answer}</챗봇_답변>\n<인용_근거>\n{cites or '(없음)'}\n</인용_근거>")
    r = client.messages.create(model=JUDGE_MODEL, max_tokens=4000, system=JUDGE_SYSTEM,
                               output_config={"effort": "low",
                                              "format": {"type": "json_schema", "schema": JUDGE_SCHEMA}},
                               messages=[{"role": "user", "content": prompt}])
    if r.stop_reason == "refusal":
        return {"correct": "n/a", "grounded": None, "reason": "judge refusal"}
    return json.loads(next(b.text for b in r.content if b.type == "text"))


def load_dialogs(args):
    if not args.single:
        return json.load(open(os.path.join(HERE, "scenarios.json"), encoding="utf-8"))
    qs = {q["id"]: q["question"] for q in json.load(open(os.path.join(ROOT, "sample_submission.json"),
                                                         encoding="utf-8"))["results"]}
    gold = json.load(open(os.path.join(ROOT, "gold.json"), encoding="utf-8"))
    return [{"id": g["id"], "turns": [{"user": qs[g["id"]], "gold": g["id"]}]} for g in gold][:args.limit or None]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--single", action="store_true", help="gold.json 단일턴 평가")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="", help="쉼표로 시나리오 id 일부만")
    ap.add_argument("--backend", choices=["api", "headless"], default="headless")
    ap.add_argument("--no-answer-cache", action="store_true", help="headless 답변 캐시 끄기")
    ap.add_argument("--layout", choices=["stable", "naive"], default="stable", help="headless 기록 배치 (캐시 비교 실험)")
    ap.add_argument("--model", default=None, help="기본: headless=claude-haiku-5-5, api=claude-opus-5-5")
    ap.add_argument("--effort", default="medium")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    if args.model is None:
        from headless import MODEL as HEADLESS_MODEL
        args.model = HEADLESS_MODEL if args.backend == "headless" else MODEL

    gold = {g["id"]: g for g in json.load(open(os.path.join(ROOT, "gold.json"), encoding="utf-8"))}
    dialogs = load_dialogs(args)
    if args.only:
        dialogs = [d for d in dialogs if d["id"] in args.only.split(",")]
    retriever = PolicyRetriever()
    if args.backend == "headless":
        from headless import HeadlessPolicyChatbot, ensure_mcp_server
        ensure_mcp_server()
        bot = HeadlessPolicyChatbot(model=args.model, effort=args.effort, use_answer_cache=not args.no_answer_cache,
                                    layout=args.layout)
        client = None
        if args.judge:
            sys.exit("--judge 는 API 키가 필요합니다 (headless 에서는 LLM 심사 없이 자동 지표만)")
    else:
        client = anthropic.Anthropic()
        bot = PolicyChatbot(retriever, model=args.model, effort=args.effort, client=client)

    rows = []
    for d in dialogs:
        bot.reset()
        history = ""
        print(f"\n=== {d['id']}")
        for ti, t in enumerate(d["turns"]):
            t0 = time.time()
            turn = bot.ask(t["user"])
            row = {"dialog": d["id"], "turn": ti, "user": t["user"], "gold": t.get("gold"), "sec": round(time.time() - t0, 1),
                   "error": turn.error, "tool_calls": turn.tool_calls, "usage": turn.usage}
            if turn.answer:
                row.update(answer=turn.answer.answer, answer_type=turn.answer.answer_type,
                           citations=[vars(c) | {"text": ""} for c in turn.citations])
                n = len(turn.citations)
                row["cite_valid"] = (sum(c.status in ("exact", "approx") for c in turn.citations) / n) if n else None
            if t.get("gold"):
                g = gold[t["gold"]]
                base_ids = [h["id"] for h in retriever.search(t["user"])]
                row["base_hit"] = hit(base_ids, g["snippets"], retriever)
                row["retr_hit"] = hit(turn.retrieved_ids, g["snippets"], retriever)
                ok_cites = [c.chunk_id for c in turn.citations if c.status in ("exact", "approx")]
                row["cite_hit"] = hit(ok_cites, g["snippets"], retriever)
                if args.judge and turn.answer:
                    row["judge"] = judge(client, history, turn, g)
            if t.get("expect_type"):
                row["type_ok"] = bool(turn.answer) and turn.answer.answer_type in t["expect_type"]
            rows.append(row)
            q_used = [c["input"].get("query") for c in turn.tool_calls if c["name"] == "search_policy"]
            flags = " ".join(f"{k}={row[k]}" for k in ("base_hit", "retr_hit", "cite_hit", "cite_valid", "type_ok")
                             if k in row and row[k] is not None)
            print(f"- {t['user']}\n    검색어: {q_used}\n    {flags} {row.get('judge', {}).get('correct', '')}"
                  f"{'  ERROR ' + turn.error if turn.error else ''}")
            history += f"고객: {t['user']}\n챗봇: {turn.answer.answer if turn.answer else turn.error}\n"

    summary = summarize(rows)
    print("\n" + json.dumps(summary, ensure_ascii=False, indent=1))
    os.makedirs(os.path.join(HERE, "eval_results"), exist_ok=True)
    tag = args.tag or f"{'single' if args.single else 'multi'}_{args.backend}_{args.model}_{args.effort}"
    out = os.path.join(HERE, "eval_results", f"{tag}.json")
    json.dump({"args": vars(args), "summary": summary, "rows": rows}, open(out, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("saved", out)


def summarize(rows):
    def rate(key, sub=None):
        v = [r[key] for r in (sub or rows) if r.get(key) is not None]
        return round(sum(map(float, v)) / len(v), 3) if v else None
    follow = [r for r in rows if r.get("gold") and r["turn"] > 0]   # 이전 맥락이 필요한 후속 질문
    s = {"turns": len(rows), "errors": sum(bool(r["error"]) for r in rows),
         "base_hit": rate("base_hit"), "retr_hit": rate("retr_hit"), "cite_hit": rate("cite_hit"),
         "cite_valid": rate("cite_valid"), "type_ok": rate("type_ok"),
         "followup_base_hit": rate("base_hit", follow), "followup_retr_hit": rate("retr_hit", follow),
         "avg_tool_calls": round(sum(len(r["tool_calls"]) for r in rows) / max(1, len(rows)), 2),
         "avg_sec": round(sum(r["sec"] for r in rows) / max(1, len(rows)), 1)}
    for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
        s[k] = sum(r["usage"].get(k, 0) for r in rows)
    j = [r["judge"] for r in rows if "judge" in r]
    if j:
        s["judge_correct"] = round(sum({"yes": 1, "partial": 0.5}.get(x["correct"], 0) for x in j) / len(j), 3)
        s["judge_grounded"] = round(sum(bool(x["grounded"]) for x in j) / len(j), 3)
    return s


if __name__ == "__main__":
    main()

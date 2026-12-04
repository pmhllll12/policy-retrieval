"""터미널 챗봇: python chatbot/cli.py [--backend=headless|api] [--model=claude-haiku-5-5] [--effort=medium] [--debug]
headless: API 키 없이 Claude Code(claude -p) 구독으로 실행
명령: /reset 대화 초기화, /quit 종료
"""
import argparse
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bot import MODEL, PolicyChatbot, render_answer  # noqa: E402
from engine import PolicyRetriever  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["api", "headless"], default="headless")
    ap.add_argument("--model", default=None, help="기본: headless=claude-haiku-5-5, api=claude-opus-5-5")
    ap.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--debug", action="store_true", help="도구 호출·토큰 사용량 표시")
    args = ap.parse_args()
    if args.model is None:
        from headless import MODEL as HEADLESS_MODEL
        args.model = HEADLESS_MODEL if args.backend == "headless" else MODEL

    print("검색 모델 불러오는 중...")
    if args.backend == "headless":
        from headless import HeadlessPolicyChatbot, ensure_mcp_server
        ensure_mcp_server()
        bot = HeadlessPolicyChatbot(model=args.model, effort=args.effort)
    else:
        bot = PolicyChatbot(PolicyRetriever(), model=args.model, effort=args.effort)
    print("ThePride신한우리아이치아보험PlusⅢ 약관 상담 챗봇입니다. (/reset, /quit)\n")
    on_event = (lambda k, p: print(f"  · {p['name']} {p['input']}")) if args.debug else None
    while True:
        try:
            q = input("고객> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q:
            continue
        if q == "/quit":
            break
        if q == "/reset":
            bot.reset()
            print("대화를 초기화했습니다.\n")
            continue
        turn = bot.ask(q, on_event)
        print("\n챗봇> " + render_answer(turn, show_bad=args.debug) + "\n")
        if args.debug:
            print(f"  usage={turn.usage}\n")


if __name__ == "__main__":
    main()

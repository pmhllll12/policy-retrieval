"""웹 챗봇 UI: streamlit run chatbot/app.py  [-- --backend=api]  (기본: headless)"""
import argparse
import os
import sys

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bot import MODEL, PolicyChatbot  # noqa: E402
from engine import PolicyRetriever  # noqa: E402

_ap = argparse.ArgumentParser()
_ap.add_argument("--backend", choices=["api", "headless"], default="headless")
BACKEND = _ap.parse_known_args()[0].backend

st.set_page_config(page_title="치아보험 약관 상담 챗봇", page_icon="🦷")
STATUS = {"exact": "✅ 원문 일치", "approx": "🟡 원문과 거의 일치",
          "bad_quote": "❌ 인용문 불일치", "unknown_id": "❌ 검색되지 않은 근거"}
TYPE = {"answered": "", "partial": "일부만 확인됨", "not_in_policy": "약관에 없는 내용", "clarify": "추가 확인 필요"}


@st.cache_resource(show_spinner="검색 모델(bge-m3, ko-reranker) 불러오는 중...")
def get_retriever():
    if BACKEND == "headless":   # 검색은 MCP 서버 프로세스에서
        from headless import ensure_mcp_server
        ensure_mcp_server()
        return None
    return PolicyRetriever()


def make_bot(effort):
    r = get_retriever()
    if BACKEND == "headless":
        from headless import HeadlessPolicyChatbot
        return HeadlessPolicyChatbot(effort=effort)   # 모델 기본값은 headless.MODEL (Haiku)
    return PolicyChatbot(r, model=MODEL, effort=effort)


with st.sidebar:
    st.header("설정")
    effort = st.selectbox("추론 강도(effort)", ["low", "medium", "high"], index=1)
    show_debug = st.toggle("검색 과정 보기", value=True)
    if st.button("새 대화"):
        st.session_state.pop("bot", None)
        st.session_state.pop("turns", None)

if "bot" not in st.session_state:
    st.session_state.bot = make_bot(effort)
    st.session_state.turns = []
bot = st.session_state.bot
bot.effort = effort   # effort 는 요청 파라미터라 대화 중에 바꿔도 이력 검증에 영향 없음

st.title("🦷 ThePride 치아보험 약관 상담")
st.caption("약관 원문을 검색해 근거와 함께 답합니다. 실제 보험금 지급은 회사 심사 결과에 따릅니다."
           + (" (headless: Claude Code 구독)" if BACKEND == "headless" else ""))


def show_turn(turn):
    with st.chat_message("user"):
        st.write(turn.user)
    with st.chat_message("assistant"):
        if turn.error:
            st.error(turn.error)
            return
        a = turn.answer
        if TYPE[a.answer_type]:
            st.caption(f"ℹ️ {TYPE[a.answer_type]}")
        st.markdown(a.answer)
        if turn.citations:
            with st.expander(f"근거 {len(turn.citations)}건"):
                for i, c in enumerate(turn.citations, 1):
                    pg = f" · p.{', '.join(map(str, c.pages))}" if c.pages else ""
                    st.markdown(f"**[{i}] {c.section} | {c.title}{pg}** — {STATUS[c.status]}")
                    st.markdown(f"> {c.quote}")
        if show_debug and turn.tool_calls:
            with st.expander("검색 과정"):
                for tc in turn.tool_calls:
                    st.code(f"{tc['name']}({tc['input']}) → {tc['result_ids']}", language=None)
                st.caption(f"tokens: {turn.usage}")
        if a.follow_ups:
            st.caption("이어서 물어볼 만한 질문: " + " · ".join(a.follow_ups))


for t in st.session_state.turns:
    show_turn(t)

if q := st.chat_input("약관에 대해 궁금한 점을 물어보세요"):
    with st.status("약관 검색 중...", expanded=show_debug) as status:
        turn = bot.ask(q, lambda k, p: status.write(f"🔎 {p['name']}: {p['input']}"))
        status.update(label="완료", state="complete", expanded=False)
    st.session_state.turns.append(turn)
    show_turn(turn)

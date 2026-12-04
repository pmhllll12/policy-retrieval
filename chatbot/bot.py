"""보험 상담용 멀티턴 RAG 챗봇 (Claude API).

구성 요소 (과제 항목과 대응)
- 멀티턴 대화      : self.messages 에 대화 전체를 '덧붙이기만(append-only)' 하며 유지
- Function calling : search_policy / read_clause 두 도구를 Claude가 스스로 골라 호출 (strict 스키마)
- Structured Outputs: 최종 답변을 JSON 스키마(answer, citations, answer_type, follow_ups)로 강제
- 근거 인용 답변    : citations 의 chunk_id·인용문을 실제 검색된 원문과 대조해 검증 (verify_citations)
- Context Engineering:
    * 고정 system 프롬프트(역할·규칙·약관 구조·구어체→약관 용어) + prompt caching
    * 도구 결과는 id/섹션/조항/쪽 메타데이터를 붙인 짧은 형식으로만 전달
    * 대명사·생략("그 특약은요?")은 Claude가 대화 맥락으로 풀어 '독립된 검색어'로 다시 써서 검색
    * 오래된 도구 결과는 서버 측 context editing(clear_tool_uses)으로 정리 → 히스토리를 직접 고치지 않음
      (Opus 5.5 의 preserved thinking: 이전 메시지를 수정하면 thinking 블록이 무효가 되므로)
"""
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

MODEL = os.environ.get("CHATBOT_MODEL", "claude-opus-5-5")
MAX_TOOL_ROUNDS = 6
BETAS = [
    "context-management-2025-06-27",       # 서버 측 오래된 도구 결과 정리
    "server-side-fallback-2026-07-01",     # 안전 분류기 거절 시 다른 모델로 자동 재시도
]

# ---------------------------------------------------------------- 프롬프트
SYSTEM_TEMPLATE = """너는 'ThePride신한우리아이치아보험PlusⅢ(무배당, 갱신형)' 약관 상담 챗봇이다.
고객(계약자·피보험자, 보험 비전문가)의 질문에 **약관 원문에 근거해서만** 답한다.

<약관_구조>
{sections}
- 특약명이 언급되지 않은 일반 질문은 대부분 '주계약' 또는 '안내자료'에 답이 있다.
- 보험금 지급률(가입금액의 몇 %)은 주계약/특약의 '부표1 보험금 지급기준표'와 안내자료 16~18쪽에 있다.
- 장해 판정은 '[별첨2] 장해분류표', 법령 인용은 '[별첨1]'에 있다.
</약관_구조>

<구어체_약관용어>
그만두다/해약=해지, 가입 되돌리기=청약 철회, 되살리다=부활(효력회복), 돈 받을 사람=보험수익자,
이익 나눠주는 돈=배당금, 젖니=유치, 어른 이=영구치, 이 뽑기=발치, 신경치료=치수치료,
스케일링=치석제거, 입 전체 엑스레이=파노라마촬영, 미리 받는 돈=가지급, 미리 한꺼번에 내기=선납,
병력 말하기=계약 전 알릴 의무, 다시 이어가기=갱신
</구어체_약관용어>

<검색_규칙>
- 답하기 전에 반드시 search_policy 로 근거를 찾는다. 기억이나 일반 상식으로 답하지 않는다.
- **매 질문마다 search_policy 를 최소 1번 새로 호출한다.** 앞 턴에서 본 조항으로 답할 수 있을 것 같아도
  새 질문의 쟁점으로 다시 검색해 확인한다. read_clause 는 이번 턴 검색 결과를 보완할 때만 쓴다.
- 생략·대명사가 있는 후속 질문은 **직전 답변이 다룬 상황(절차·조항)의 연장**으로 먼저 해석한다.
  예: 해지 환급금 설명 뒤 "그럼 특약은요?" → '계약 해지 시 특약의 해약환급금'. 다른 주제로 넓히지 않는다.
- 검색어는 **대화 맥락 없이도 이해되는 완결된 문장**으로 쓴다. 이전 대화의 "그거", "그 특약", "그럼 ~는요?"는
  실제 대상(특약명, 조항, 담보명)으로 바꿔 쓴다. 약관 용어도 함께 넣으면 잘 찾힌다.
- 질문이 특정 특약/별첨에 관한 것이면 section 을 지정한다. 아니면 "자동".
  단, 보장개시일·면책기간·부활·해지·납입처럼 주계약·안내자료에도 공통 규정이 있는 쟁점은 "자동"으로도 한 번 검색한다.
- 질문에 여러 쟁점이 있으면 쟁점별로 나눠 검색한다(한 번에 여러 도구 호출 가능).
- 결과 passage 가 답 문장 중간에서 잘렸거나 앞뒤 항이 필요하면 read_clause 로 조항 전체를 읽는다.
- 2~3번 찾아도 근거가 없으면 더 찾지 말고 "약관에서 확인되지 않는다"고 답한다.
</검색_규칙>

<답변_규칙>
- answer: 한국어 존댓말. 결론을 첫 문장에 쓰고, 조건·예외를 이어서 짧게 설명한다(보통 3~6문장).
  숫자(%, 일, 개월, 횟수)는 약관 그대로 쓴다. 약관 용어 뒤에 쉬운 말을 괄호로 덧붙여도 좋다.
- 근거가 된 문장 뒤에 [1], [2] 처럼 citations 의 순번(1부터)을 붙인다.
- citations: 답의 근거가 된 passage 의 chunk_id 와, 그 passage 에서 **글자 그대로 복사한** 핵심 문장(quote, 200자 이내).
  검색 결과에 나오지 않은 chunk_id 를 만들거나 문장을 바꿔 쓰지 않는다.
- answer_type:
  answered = 근거로 충분히 답함 / partial = 일부만 확인됨 /
  not_in_policy = 이 약관에 없는 내용(다른 상품, 개인 계약 조회 등) / clarify = 질문이 모호해서 되물어야 함
- 개인의 실제 지급 여부·금액은 심사 결과에 따라 달라질 수 있으면 그 점을 한 문장으로 알린다.
- follow_ups: 고객이 이어서 물어볼 만한 짧은 질문 0~3개.
</답변_규칙>"""

TOOLS_TEMPLATE = [
    {
        "name": "search_policy",
        "description": "보험 약관에서 질문과 관련된 passage(약 500자) 상위 5개를 찾는다. "
                       "결과마다 chunk_id, 섹션, 조항 제목, 쪽 번호, 원문이 나온다.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string",
                          "description": "대화 맥락 없이도 뜻이 통하는 완결된 검색 문장 (대명사·생략을 풀어 쓸 것)"},
                "section": {"type": "string", "enum": None,  # __init__ 에서 섹션 목록으로 채움
                            "description": "검색을 우선할 섹션. 특정 특약/별첨 질문이 아니면 '자동'"},
            },
            "required": ["query", "section"],
            "additionalProperties": False,
        },
    },
    {
        "name": "read_clause",
        "description": "search_policy 결과의 chunk_id 가 속한 조항 전체 원문을 읽는다. "
                       "passage 가 잘려 답의 앞뒤 문장/항이 필요할 때만 쓴다.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"chunk_id": {"type": "string", "description": "예: c00246"}},
            "required": ["chunk_id"],
            "additionalProperties": False,
        },
    },
]


class Citation(BaseModel):
    chunk_id: str
    quote: str = Field(description="passage 에서 그대로 복사한 근거 문장")


class FinalAnswer(BaseModel):
    answer: str
    citations: list[Citation]
    answer_type: Literal["answered", "partial", "not_in_policy", "clarify"]
    follow_ups: list[str]


ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "citations": {"type": "array", "items": {
            "type": "object",
            "properties": {"chunk_id": {"type": "string"}, "quote": {"type": "string"}},
            "required": ["chunk_id", "quote"], "additionalProperties": False}},
        "answer_type": {"type": "string", "enum": ["answered", "partial", "not_in_policy", "clarify"]},
        "follow_ups": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["answer", "citations", "answer_type", "follow_ups"],
    "additionalProperties": False,
}


# ---------------------------------------------------------------- 인용 검증
def norm(s):
    """NFKC + 공백·문장부호 제거 (대회 채점 정규화와 동일)."""
    s = unicodedata.normalize("NFKC", s)
    return "".join(ch for ch in s if not ch.isspace() and not unicodedata.category(ch).startswith("P"))


def bigram_coverage(part, whole):
    a, b = norm(part), norm(whole)
    g = Counter(a[i:i + 2] for i in range(len(a) - 1))
    p = Counter(b[i:i + 2] for i in range(len(b) - 1))
    total = sum(g.values())
    return sum(min(c, p[k]) for k, c in g.items()) / total if total else 0.0


@dataclass
class CheckedCitation:
    chunk_id: str
    quote: str
    status: str            # exact | approx | bad_quote | unknown_id
    section: str = ""
    title: str = ""
    pages: list = field(default_factory=list)
    text: str = ""


def verify_citations(citations, seen):
    """chunk_id 가 이번 대화에서 실제로 검색된 것인지, quote 가 원문에 있는지 확인."""
    out = []
    for c in citations:
        src = seen.get(c.chunk_id)
        if src is None:
            out.append(CheckedCitation(c.chunk_id, c.quote, "unknown_id"))
            continue
        full = src.get("clause_text") or src["text"]
        if norm(c.quote) and norm(c.quote) in norm(full):
            st = "exact"
        elif bigram_coverage(c.quote, full) >= 0.8:
            st = "approx"
        else:
            st = "bad_quote"
        out.append(CheckedCitation(c.chunk_id, c.quote, st, src["section"], src["title"],
                                   src.get("pages", []), src["text"]))
    return out


# ---------------------------------------------------------------- 챗봇
@dataclass
class TurnResult:
    user: str
    answer: FinalAnswer | None
    citations: list            # list[CheckedCitation]
    tool_calls: list           # [{"name", "input", "result_ids"}]
    retrieved_ids: list        # 이번 턴에 검색된 chunk_id (순서대로, 중복 제거)
    usage: dict
    error: str | None = None


class PolicyChatbot:
    def __init__(self, retriever, model=MODEL, effort="medium", client=None, use_fallback=True):
        self.r = retriever
        self.model = model
        self.effort = effort
        self.client = client or anthropic.Anthropic()
        self.use_fallback = use_fallback
        sec_lines = "\n".join(f"- {s}" for s in retriever.section_names)
        self.system = SYSTEM_TEMPLATE.format(sections=sec_lines)   # 세션 내내 고정
        self.tools = json.loads(json.dumps(TOOLS_TEMPLATE))
        self.tools[0]["input_schema"]["properties"]["section"]["enum"] = ["자동"] + retriever.section_names
        self.messages = []          # append-only 대화 기록 (assistant 는 response.content 그대로)
        self.seen = {}              # 이번 대화에서 검색된 chunk_id -> chunk (인용 검증용)

    # ------------------------------------------------------------ 도구
    def _format_hits(self, hits):
        lines = []
        for h in hits:
            pg = ",".join(map(str, h.get("pages", [])))
            lines.append(f"<passage chunk_id=\"{h['id']}\" section=\"{h['section']}\" "
                         f"title=\"{h['title']}\" pages=\"{pg}\">\n{h['text']}\n</passage>")
        return "\n".join(lines) or "검색 결과 없음"

    def run_tool(self, name, inp):
        if name == "search_policy":
            query = (inp.get("query") or "").strip()
            if not query:
                return "오류: query 가 비어 있습니다.", [], True
            sec = inp.get("section")
            hits = self.r.search(query, None if sec in (None, "자동") else sec)
            for h in hits:
                self.seen.setdefault(h["id"], h)
            return self._format_hits(hits), [h["id"] for h in hits], False
        if name == "read_clause":
            cid = inp.get("chunk_id", "")
            cl = self.r.read_clause(cid)
            if cl is None:
                return f"오류: chunk_id '{cid}' 가 없습니다. search_policy 결과의 id 를 쓰세요.", [], True
            base = self.seen.setdefault(cid, {**self.r.by_id[cid]})
            base["clause_text"] = cl["text"]   # 조항 전체에서 인용해도 검증되도록
            return (f"<clause chunk_id=\"{cid}\" section=\"{cl['section']}\" title=\"{cl['title']}\">\n"
                    f"{cl['text']}\n</clause>"), [cid], False
        return f"오류: 알 수 없는 도구 {name}", [], True

    # ------------------------------------------------------------ API 호출
    def _create(self, final_round=False):
        kw = dict(
            model=self.model,
            max_tokens=16000,
            system=self.system,
            tools=self.tools,
            messages=self.messages,
            cache_control={"type": "ephemeral"},           # 대화가 길어져도 앞부분은 캐시 재사용
            output_config={"effort": self.effort,
                           "format": {"type": "json_schema", "schema": ANSWER_SCHEMA}},
            context_management={"edits": [{
                "type": "clear_tool_uses_20250919",
                "trigger": {"type": "input_tokens", "value": 40000},
                "keep": {"type": "tool_uses", "value": 6},
                "clear_at_least": {"type": "input_tokens", "value": 10000},
            }]},
            betas=list(BETAS),
        )
        if final_round:
            kw["tool_choice"] = {"type": "none"}
        if self.use_fallback:
            kw["fallbacks"] = "default"
        else:
            kw["betas"].remove("server-side-fallback-2026-07-01")
        return self.client.beta.messages.create(**kw)

    def ask(self, user_text, on_event=None):
        """한 턴 처리. on_event(kind, payload) 로 진행 상황(도구 호출 등)을 UI에 알릴 수 있다."""
        emit = on_event or (lambda *a: None)
        self.messages.append({"role": "user", "content": user_text})
        calls, retrieved = [], []
        usage = Counter()
        for rnd in range(MAX_TOOL_ROUNDS + 1):
            try:
                resp = self._create(final_round=(rnd == MAX_TOOL_ROUNDS))
            except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
                if rnd == 0:   # 아직 아무 응답도 붙지 않았으면 방금 넣은 질문만 되돌림 (마지막 메시지라 이력 수정 아님)
                    self.messages.pop()
                msg = (f"API 오류 {e.status_code}: {e.message}" if isinstance(e, anthropic.APIStatusError)
                       else "네트워크 오류")
                return TurnResult(user_text, None, [], calls, retrieved, dict(usage), error=msg)
            for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
                usage[k] += getattr(resp.usage, k, 0) or 0
            self.messages.append({"role": "assistant", "content": resp.content})

            if resp.stop_reason == "refusal":
                return TurnResult(user_text, None, [], calls, retrieved, dict(usage),
                                  error="모델이 이 요청에 대한 응답을 거절했습니다.")
            if resp.stop_reason == "pause_turn":
                continue
            if resp.stop_reason == "tool_use":
                results = []
                for b in resp.content:
                    if b.type != "tool_use":
                        continue
                    emit("tool", {"name": b.name, "input": b.input})
                    text, ids, is_err = self.run_tool(b.name, b.input)
                    calls.append({"name": b.name, "input": b.input, "result_ids": ids})
                    retrieved += [i for i in ids if i not in retrieved]
                    results.append({"type": "tool_result", "tool_use_id": b.id,
                                    "content": text, **({"is_error": True} if is_err else {})})
                if rnd + 1 == MAX_TOOL_ROUNDS:
                    results.append({"type": "text", "text": "검색 횟수 한도에 도달했습니다. 지금까지 찾은 근거로 답하세요."})
                self.messages.append({"role": "user", "content": results})
                continue
            if resp.stop_reason == "max_tokens":
                return TurnResult(user_text, None, [], calls, retrieved, dict(usage), error="응답이 너무 길어 잘렸습니다.")

            text = next((b.text for b in reversed(resp.content) if b.type == "text"), "")
            try:
                ans = FinalAnswer.model_validate_json(text)
            except Exception as e:  # 스키마 강제라 드묾
                return TurnResult(user_text, None, [], calls, retrieved, dict(usage),
                                  error=f"답변 JSON 파싱 실패: {e}")
            checked = verify_citations(ans.citations, self.seen)
            self.r.save()
            return TurnResult(user_text, ans, checked, calls, retrieved, dict(usage))
        return TurnResult(user_text, None, [], calls, retrieved, dict(usage), error="도구 호출 한도 초과")

    def reset(self):
        self.messages, self.seen = [], {}


def render_answer(turn, show_bad=False):
    """터미널/마크다운 출력용: 본문 + 검증된 근거 목록."""
    if turn.error:
        return f"⚠️ {turn.error}"
    a = turn.answer
    lines = [a.answer, ""]
    mark = {"exact": "✔", "approx": "≈", "bad_quote": "✖ 인용문 불일치", "unknown_id": "✖ 검색되지 않은 근거"}
    for i, c in enumerate(turn.citations, 1):
        if c.status in ("bad_quote", "unknown_id") and not show_bad:
            lines.append(f"[{i}] {mark[c.status]} ({c.chunk_id})")
            continue
        pg = f" p.{','.join(map(str, c.pages))}" if c.pages else ""
        lines.append(f"[{i}] {mark[c.status]} {c.section} | {c.title}{pg}\n    \"{c.quote}\"")
    if a.follow_ups:
        lines += ["", "이어서 물어볼 만한 질문: " + " / ".join(a.follow_ups)]
    return "\n".join(lines)

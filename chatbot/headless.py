"""헤드리스 Claude Code(`claude -p`) 백엔드 — API 키 없이 Claude 구독으로 동작하는 같은 챗봇.

bot.py(API 버전)와 같은 ask() -> TurnResult 인터페이스라 cli/app/eval 에서 --backend=headless 로 바꿔 쓴다.

직접 설계한 부분
1) 시스템 프롬프트: --system-prompt-file 로 Claude Code 기본 프롬프트를 '통째로 교체'.
   내장 도구(Bash/Read 등)는 --tools "" 로 끄고, 사용자 설정·CLAUDE.md·다른 MCP 는
   --setting-sources "" / --strict-mcp-config / 빈 작업 폴더로 차단 → 모델이 보는 것은 우리가 준 것뿐.
2) 대화 기록(멀티턴): Claude Code 세션(--resume)에 맡기지 않고 매 턴 새 프로세스 + 우리가 만든 기록을 넣는다.
   - 기록 = [요약 블록?] + 지난 턴들(질문 블록, 답변 블록) + 이번 질문 블록  (텍스트 블록 배열)
   - 지난 턴의 '질문 블록'은 처음 보냈던 것과 한 글자도 다르지 않게 다시 보낸다 → 아래 3)의 캐시 적중 조건
   - 답변 블록에는 답변 본문 + 인용한 근거(chunk_id·인용문) + 모델이 갱신한 '상담 메모'만 남긴다.
     검색 결과 원문(passage 5개×500자)은 다음 턴에 넘기지 않는다 → 필요하면 다시 검색.
   - 단계식 압축: 원문 그대로 둔 턴이 MAX_VERBATIM 을 넘으면 오래된 턴들을 '그 시점의 상담 메모' 한 블록으로
     접고 최근 KEEP_AFTER_COMPACT 턴만 남긴다. 매 턴 조금씩 자르지 않고 가끔 한 번에 접어서 캐시 손실을 1회로 제한.
   - 상담 메모는 Structured Output 의 memo 필드로 모델이 매 턴 갱신 (요약용 추가 호출 없음).
3) 캐싱
   - 프롬프트 캐시: Claude Code 는 입력의 cache_control 표시를 받지 않고(빈 응답) 캐시 위치를 스스로 정한다.
     그래서 '앞부분을 바이트 단위로 고정'하는 쪽으로 설계: 시스템 프롬프트·도구 목록 고정(시각·랜덤값 없음),
     기록은 덧붙이기만, 바뀌는 내용(현재 질문)은 맨 뒤. 실제 적중은 usage 의 cache_read 로 측정.
   - 검색 결과 캐시: mcp_server.py 메모리 LRU + 리랭커 점수 디스크 캐시
   - 답변 캐시(선택): (모델, effort, 시스템 프롬프트, 입력 전체) 해시 -> 결과. 평가 재실행 시 같은 입력은 호출 생략.
"""
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from bot import ANSWER_SCHEMA, SYSTEM_TEMPLATE, FinalAnswer, TurnResult, verify_citations  # noqa: E402

MODEL = os.environ.get("CHATBOT_MODEL", "claude-haiku-5-5")   # 헤드리스 기본: Haiku (평가에서 Opus와 비슷, 더 빠름)
PORT = int(os.environ.get("POLICY_MCP_PORT", "8765"))
TOOL_PREFIX = "mcp__policy__"
MAX_VERBATIM = 6          # 원문 그대로 둘 최대 턴 수
KEEP_AFTER_COMPACT = 2    # 압축 후 남길 최근 턴 수
MAX_TURNS = 10            # 한 질문에서 허용할 모델 왕복 수 (도구 호출 + StructuredOutput 포함)
ANSWER_CACHE = os.path.join(ROOT, "cache", "headless_answers.json")

HEADLESS_ADDENDUM = """

<대화_기록_형식>
사용자 메시지는 다음 순서의 블록으로 온다.
1. <상담_요약> (있을 때만): 오래된 대화를 접은 메모
2. <턴 n 질문> / <턴 n 답변>: 지난 대화. 답변 블록에는 그때 인용한 근거와 상담 메모가 있다.
3. 마지막 <턴 n 질문> (뒤에 답변 블록이 없는 것): 이번에 답할 질문
지난 턴에 인용한 chunk_id 는 다시 인용해도 되지만, 새 내용은 반드시 새로 검색해서 확인한다.
</대화_기록_형식>

<상담_메모_규칙>
memo: 다음 턴을 위해 상담 상황을 300자 이내로 갱신한다.
고객 정보(예: 피보험자 나이·관계), 지금 이야기 중인 주제·특약·조항, 이미 확인해 준 핵심 숫자/조건.
이전 메모 중 여전히 유효한 내용은 유지하고, 끝난 주제는 한 줄로 줄인다.
</상담_메모_규칙>"""

HEADLESS_SCHEMA = json.loads(json.dumps(ANSWER_SCHEMA))
HEADLESS_SCHEMA["properties"]["memo"] = {"type": "string"}
HEADLESS_SCHEMA["required"].append("memo")


class HeadlessAnswer(FinalAnswer):
    memo: str = ""


def _port_open(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def ensure_mcp_server(port=PORT, timeout=300):
    """검색 MCP 서버가 없으면 띄우고 준비될 때까지 기다린다 (모델 로딩 ~40초)."""
    if _port_open(port):
        return None
    log = open(os.path.join(ROOT, "cache", "mcp_server.log"), "w", encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-X", "utf8", os.path.join(HERE, "mcp_server.py")],
                            stdout=log, stderr=subprocess.STDOUT, cwd=ROOT)
    t = time.time()
    while time.time() - t < timeout:
        if proc.poll() is not None:
            raise RuntimeError("MCP 서버가 종료됨: cache/mcp_server.log 확인")
        if _port_open(port):
            return proc
        time.sleep(2)
    raise TimeoutError("MCP 서버 시작 시간 초과")


class ChunkStore:
    """인용 검증용 경량 저장소 (검색 모델 없이 chunks.json/units.json 만)."""

    def __init__(self):
        self.chunks = json.load(open(os.path.join(ROOT, "chunks.json"), encoding="utf-8"))
        self.by_id = {c["id"]: c for c in self.chunks}
        self.section_names = sorted({c["section"] for c in self.chunks})


class HeadlessPolicyChatbot:
    def __init__(self, model=MODEL, effort="medium", use_answer_cache=False, store=None, layout="stable"):
        """layout: stable = 캐시 친화(덧붙이기만) / naive = 비교용(매 턴 바뀌는 메모를 맨 앞에 둠)"""
        self.model, self.effort, self.layout = model, effort, layout
        self.store = store or ChunkStore()
        self.use_answer_cache = use_answer_cache
        self.claude = shutil.which("claude") or "claude"
        sec_lines = "\n".join(f"- {s}" for s in self.store.section_names)
        system = SYSTEM_TEMPLATE.format(sections=sec_lines).replace("search_policy", TOOL_PREFIX + "search_policy") \
            .replace("read_clause", TOOL_PREFIX + "read_clause") + HEADLESS_ADDENDUM
        self.system = system
        # 고정 파일들 (내용이 같으면 매번 같은 바이트 → 캐시 앞부분 고정)
        self.workdir = os.path.join(tempfile.gettempdir(), "policy_chatbot_headless")  # CLAUDE.md 없는 빈 폴더
        os.makedirs(self.workdir, exist_ok=True)
        self.system_file = os.path.join(self.workdir, "system_prompt.txt")
        open(self.system_file, "w", encoding="utf-8").write(system)
        self.mcp_file = os.path.join(self.workdir, "mcp.json")
        json.dump({"mcpServers": {"policy": {"type": "http", "url": f"http://127.0.0.1:{PORT}/mcp"}}},
                  open(self.mcp_file, "w", encoding="utf-8"))
        self._answer_cache = (json.load(open(ANSWER_CACHE, encoding="utf-8"))
                              if use_answer_cache and os.path.exists(ANSWER_CACHE) else {})
        self.reset()

    def reset(self):
        self.summary = ""          # 압축된 오래된 대화 (상담 메모)
        self.turn_blocks = []      # [(질문 블록 텍스트, 답변 블록 텍스트)] — 원문 그대로 유지
        self.turn_no = 0
        self.seen = {}             # 대화 중 검색된 chunk_id -> chunk (인용 검증)
        self.compactions = 0

    # ------------------------------------------------------------ 기록 → 입력 블록
    def build_content(self, question_block):
        blocks = []
        if self.layout == "naive" and self.turn_blocks:   # 비교용: 최신 메모를 맨 앞 → 앞부분이 매 턴 달라짐
            memo = self.turn_blocks[-1][1].rsplit("상담 메모: ", 1)[-1]
            blocks.append({"type": "text", "text": f"<최신_상담_메모>\n{memo}\n</최신_상담_메모>"})
        if self.summary:
            blocks.append({"type": "text", "text": f"<상담_요약>\n{self.summary}\n</상담_요약>"})
        for q, a in self.turn_blocks:
            blocks += [{"type": "text", "text": q}, {"type": "text", "text": a}]
        blocks.append({"type": "text", "text": question_block})
        return blocks

    def _remember(self, question_block, ans, citations):
        cites = "\n".join(f"- [{i}] {c.chunk_id} {c.section} | {c.title}: \"{c.quote}\""
                          for i, c in enumerate(citations, 1) if c.status in ("exact", "approx"))
        ablock = (f"<턴 {self.turn_no} 답변>\n{ans.answer}\n근거:\n{cites or '- (없음)'}\n"
                  f"상담 메모: {ans.memo}\n</턴 {self.turn_no} 답변>")
        self.turn_blocks.append((question_block, ablock))
        if len(self.turn_blocks) > MAX_VERBATIM:   # 단계식 압축
            self.summary = ans.memo
            self.turn_blocks = self.turn_blocks[-KEEP_AFTER_COMPACT:]
            self.compactions += 1

    # ------------------------------------------------------------ claude -p 실행
    def _cmd(self):
        return [self.claude, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
                "--model", self.model, "--effort", self.effort,
                "--system-prompt-file", self.system_file,
                "--tools", "", "--strict-mcp-config", "--mcp-config", self.mcp_file, "--setting-sources", "",
                "--allowedTools", TOOL_PREFIX + "search_policy", TOOL_PREFIX + "read_clause",
                "--permission-mode", "dontAsk", "--no-session-persistence", "--max-turns", str(MAX_TURNS),
                "--json-schema", json.dumps(HEADLESS_SCHEMA, ensure_ascii=False)]

    def _run(self, content, emit):
        msg = {"type": "user", "message": {"role": "user", "content": content}}
        proc = subprocess.Popen(self._cmd(), cwd=self.workdir, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8")
        proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        proc.stdin.close()
        calls, results, final = [], {}, None
        for line in proc.stdout:   # 스트리밍으로 읽어 도구 호출을 UI에 바로 표시
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if e.get("type") == "assistant":
                for b in e["message"].get("content", []):
                    if b.get("type") == "tool_use" and b["name"].startswith(TOOL_PREFIX):
                        name = b["name"][len(TOOL_PREFIX):]
                        calls.append({"id": b["id"], "name": name, "input": b["input"]})
                        emit("tool", {"name": name, "input": b["input"]})
            elif e.get("type") == "user":
                for b in e["message"].get("content", []):
                    if isinstance(b, dict) and b.get("type") == "tool_result":
                        c = b.get("content")
                        if isinstance(c, list):
                            c = "\n".join(x.get("text", "") for x in c if isinstance(x, dict))
                        if isinstance(c, str) and c.startswith('{"result"'):   # 구조화 래핑 대비
                            try:
                                c = json.loads(c)["result"]
                            except (json.JSONDecodeError, KeyError):
                                pass
                        results[b["tool_use_id"]] = c or ""
            elif e.get("type") == "result":
                final = e
        proc.wait(timeout=60)
        err = proc.stderr.read()
        for c in calls:
            c["result"] = results.get(c["id"], "")
        return final, calls, err

    def _absorb(self, calls):
        """도구 결과 텍스트에서 chunk_id 를 뽑아 seen 에 등록 (read_clause 는 조항 전문도)."""
        retrieved = []
        for c in calls:
            ids = re.findall(r'chunk_id="(c\d+)"', c.get("result", ""))
            c["result_ids"] = ids
            for i in ids:
                if i in self.store.by_id:
                    self.seen.setdefault(i, dict(self.store.by_id[i]))
                    if i not in retrieved:
                        retrieved.append(i)
            if c["name"] == "read_clause" and ids:
                m = re.search(r"<clause[^>]*>\n(.*)\n</clause>", c["result"], re.S)
                if m:
                    self.seen[ids[0]]["clause_text"] = m.group(1)
        return retrieved

    def ask(self, user_text, on_event=None):
        emit = on_event or (lambda *a: None)
        n = self.turn_no + 1
        qblock = f"<턴 {n} 질문>\n{user_text}\n</턴 {n} 질문>"   # 다음 턴에도 이 바이트 그대로 다시 보냄
        content = self.build_content(qblock)
        key = hashlib.md5(json.dumps([self.model, self.effort, self.system, content], ensure_ascii=False)
                          .encode("utf-8")).hexdigest()
        cached = self._answer_cache.get(key) if self.use_answer_cache else None
        if cached:
            final, calls, err = cached["final"], cached["calls"], ""
            for c in calls:
                emit("tool", {"name": c["name"], "input": c["input"], "cached": True})
        else:
            final, calls, err = self._run(content, emit)
        retrieved = self._absorb(calls)
        tool_calls = [{"name": c["name"], "input": c["input"], "result_ids": c["result_ids"]} for c in calls]
        usage = {k: (final or {}).get("usage", {}).get(k, 0) for k in
                 ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}
        usage["answer_cache_hit"] = bool(cached)
        if final is None:
            return TurnResult(user_text, None, [], tool_calls, retrieved, usage, error=f"claude 실행 실패: {err[:300]}")
        if final.get("is_error") or final.get("subtype") != "success" or not final.get("structured_output"):
            return TurnResult(user_text, None, [], tool_calls, retrieved, usage,
                              error=f"응답 실패({final.get('subtype')}): {str(final.get('result'))[:300]}")
        ans = HeadlessAnswer.model_validate(final["structured_output"])
        checked = verify_citations(ans.citations, self.seen)
        if self.use_answer_cache and not cached:
            self._answer_cache[key] = {"final": final, "calls": calls}
            json.dump(self._answer_cache, open(ANSWER_CACHE, "w", encoding="utf-8"), ensure_ascii=False)
        # 상담 메모는 '답변 블록'에 넣고, 질문 블록은 보낸 그대로 보관 (캐시 앞부분 일치)
        self.turn_no = n
        self._remember(qblock, ans, checked)
        return TurnResult(user_text, ans, checked, tool_calls, retrieved, usage)

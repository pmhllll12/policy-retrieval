# 보험 상담용 멀티턴 RAG 챗봇

대회에서 만든 약관 검색 시스템(BM25 + bge-m3 + ko-reranker) 위에 Claude(`claude-opus-5-5`)를 얹은 상담 챗봇.

## 실행
기본 백엔드는 **headless**(API 키 없이 Claude Code 구독, 아래 "헤드리스 백엔드" 참고).
```bash
python chatbot/cli.py --model=claude-haiku-5-5 --debug   # 터미널
streamlit run chatbot/app.py                             # 웹 UI
python chatbot/eval_chat.py --model=claude-haiku-5-5 --effort=low   # 멀티턴 시나리오 평가
```
API 키 버전은 `--backend=api`를 붙인다 (LLM 심사 `--judge`는 API 키 버전에서만).
```bash
$env:ANTHROPIC_API_KEY = "sk-ant-..."      # PowerShell, 코드에 넣지 말 것
python chatbot/cli.py --backend=api --debug
streamlit run chatbot/app.py -- --backend=api
python chatbot/eval_chat.py --backend=api --judge
python chatbot/eval_chat.py --backend=api --single --limit=30 --judge   # gold.json 단일턴 평가
```

## 파일
| 파일 | 역할 |
|---|---|
| `engine.py` | `retrieve.py` 파이프라인을 질문 1개씩 부를 수 있게 감싼 검색기 (`search`, `read_clause`) |
| `bot.py` | 멀티턴 대화, 도구 호출 루프, 구조화 답변, 인용 검증 |
| `cli.py` / `app.py` | 터미널 / Streamlit UI |
| `scenarios.json` | 멀티턴 평가 대화 11개 (후속 질문은 대명사·생략 포함, 정답은 gold.json id) |
| `eval_chat.py` | 평가 스크립트 → `eval_results/<tag>.json` |

## 과제 항목별 구현
| 항목 | 구현 |
|---|---|
| 멀티턴 대화 | `messages`를 append-only로 유지 (Claude 응답은 thinking 블록 포함 그대로 다시 보냄) |
| 근거 인용 답변 | 답변 문장에 `[n]` 표시 + citations(chunk_id, 원문 인용). `verify_citations`가 검색된 적 있는 chunk인지, 인용문이 원문에 있는지 검사 (exact / approx / bad_quote / unknown_id) |
| Function calling | `search_policy(query, section)`, `read_clause(chunk_id)` — `strict: true` 스키마, section은 실제 섹션명 enum |
| Structured Outputs | 최종 답변을 JSON 스키마(`answer`, `citations`, `answer_type`, `follow_ups`)로 강제 → Pydantic 검증 |
| Context Engineering | 고정 system 프롬프트(역할·약관 구조·구어체↔약관 용어·검색/답변 규칙) / 대명사를 풀어 쓴 독립 검색어로 재작성 / XML 태그 + 메타데이터가 붙은 짧은 도구 결과 / prompt caching / 오래된 도구 결과는 서버 측 context editing으로 정리 |
| 평가·개선 | `eval_chat.py`: 기준선(발화 그대로 검색) 대비 챗봇 검색 적중률, 인용 적중률·유효율, 범위 밖/모호 질문 처리, LLM 심사(정답성·근거성), 토큰·지연 |

## 설계 메모
- Opus 5.5는 이전 메시지·system·tools가 바뀌면 이전 thinking 블록이 무효가 된다(preserved thinking). 그래서 히스토리를 클라이언트에서 자르지 않고, 서버 측 `clear_tool_uses_20250919`(입력 40K 토큰 넘으면 최근 6개 도구 결과만 유지)로 정리한다.
- 안전 분류기 거절에 대비해 `fallbacks: "default"`(server-side fallback, beta)를 켰다. 끄려면 `PolicyChatbot(..., use_fallback=False)`.
- 기준선 측정(LLM 없음): 시나리오 첫 질문 8/8 적중, 후속 질문을 원문 그대로 검색하면 14/19 적중 — "그게 붙은 계약은…"처럼 특약명이 빠진 질문에서 실패 → 챗봇의 검색어 재작성이 메워야 할 부분.

---

## 헤드리스 백엔드 (API 키 없이, Claude Code 구독)

```bash
python chatbot/cli.py --model=claude-haiku-5-5 --debug
streamlit run chatbot/app.py
python chatbot/eval_chat.py --model=claude-haiku-5-5 --effort=low
```
검색 MCP 서버(`mcp_server.py`, http://127.0.0.1:8765/mcp)는 없으면 자동으로 뜬다(모델 로딩 ~40초, 로그 `cache/mcp_server.log`).
※ 구독 로그인은 본인 개발·시연용. 다른 사람이 쓰는 서비스로 배포하려면 API 키 버전을 쓸 것.

| 파일 | 역할 |
|---|---|
| `mcp_server.py` | search_policy / read_clause 를 MCP 도구로 제공 (검색 모델을 한 번만 로딩, 검색 결과 LRU 캐시) |
| `headless.py` | `claude -p` 실행, 기록 관리, 결과 파싱·인용 검증 (bot.py 와 같은 `ask()` 인터페이스) |

### 직접 설계한 부분
**시스템 프롬프트** — `--system-prompt-file`로 Claude Code 기본 프롬프트를 통째로 교체. `--tools ""`(내장 도구 끔),
`--strict-mcp-config`, `--setting-sources ""`, 빈 작업 폴더(CLAUDE.md 없음)로 모델이 보는 입력을 우리 것만으로 제한.
측정: 고정 앞부분(시스템 프롬프트+도구) ≈ 4.2K 토큰.

**기록 정리** — Claude Code 세션(`--resume`)을 쓰지 않고 매 턴 새 프로세스에 우리가 만든 기록을 넣음.
- 입력 = `[상담_요약?] + [턴 i 질문][턴 i 답변]… + [턴 n 질문]`
- 답변 블록에는 답변 + 인용 근거(chunk_id·인용문) + 상담 메모만. 검색 원문은 넘기지 않음(필요하면 재검색).
- 상담 메모는 Structured Output 의 `memo` 필드로 모델이 매 턴 갱신 → 요약용 추가 호출 없음.
- 단계식 압축: 원문 턴이 6개를 넘으면 그때의 메모로 접고 최근 2턴만 남김 (캐시 손실을 가끔 1회로).

**캐싱**
- Claude Code 는 입력의 `cache_control` 표시를 받지 않음(빈 응답, 실험으로 확인) → 캐시 위치 직접 지정 불가.
  대신 "앞부분 바이트 고정" 설계: 지난 질문 블록을 처음 보낸 그대로 재전송, 바뀌는 내용은 맨 뒤.
  → 이전 턴 요청의 끝(=직전 질문 블록)까지가 다음 턴의 앞부분과 일치해 캐시에서 읽힘.
- 검색 결과 LRU(서버 메모리) + 리랭커 점수 디스크 캐시 + 답변 캐시(평가 재실행 시 같은 입력은 호출 생략).

### 측정 (Haiku 5.5, effort low, 2026-12-02)
| 지표 | 값 |
|---|---|
| 31턴 전체: 검색 적중 base → 챗봇 | 0.815 → **0.926** |
| 후속 질문만: base → 챗봇 | 0.737 → **0.895** (대명사·생략을 풀어 쓴 검색어 효과) |
| 인용 적중 / 인용 유효율 | 0.889 / 0.993 |
| 범위 밖·모호 질문 처리 | 2/2 |
| 평균 도구 호출 / 응답 시간 | 1.74회 / 11.3초 |
| 캐시 적중률 read/(read+write), 11턴 A/B | naive 63% → stable **76%** (1회씩, 도구 호출 수가 달라 참고용) |

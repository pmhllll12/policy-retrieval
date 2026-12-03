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

### 모델 비교: Haiku 5.5 vs Opus 5.5 (headless, effort low, 같은 31턴, 2026-12-03)
결과: `eval_results/hl_haiku_low.json`, `eval_results/hl_opus_low.json`

| 지표 | Haiku 5.5 | Opus 5.5 |
|---|---|---|
| 검색 적중 (base 0.815) | **0.926** | 0.889 |
| 후속 질문 검색 적중 (base 0.737) | **0.895** | 0.842 |
| 인용 적중 | 0.889 | 0.889 |
| 인용 유효율 | 0.993 | **1.000** |
| 답변 유형 판단 | 1.0 | 1.0 |
| 턴당 도구 호출 | 1.74 | **1.03** |
| 턴당 응답 시간 | **11.3초** | 13.1초 |
| 출력 토큰 | 55K | **37K** |

- 차이가 난 턴은 5개, 적중 차이는 1~2턴이라 31턴 규모에서는 우열을 가리기 어렵다.
- Haiku는 거의 매 턴 검색을 2번(넓게 한 번 더) → 정답이 결과에 걸릴 확률은 높지만 질문을 잘못 해석한 턴이 있다
  (S1 "그때 특약은 따로 말 안 하면?" → '계약 전 알릴 의무'로 오해. Opus는 '특약 동시 부활' 조항을 정확히 찾음).
- Opus는 대부분 1번만 검색하고, 앞 턴에서 본 조항이 있으면 검색 없이 `read_clause`만 하기도 한다
  (S9 이혼 질문: 내용은 그럴듯하지만 정답 조항을 못 찾아 미적중). 인용은 모두 원문과 일치.
- 자동 지표는 '정답 조항을 찾았나'만 보므로, 내용이 맞는 답도 미적중이 될 수 있다 → 정답성은 `--judge`(API 키 필요)로 봐야 함.
- 개선 후보: 시스템 프롬프트에 "앞에서 본 조항이 있어도 새 질문은 한 번 search_policy로 확인" 규칙 추가.

### 개선 사이클: 검색 규칙 추가 (2026-12-03)
위 모델 비교에서 나온 실패를 보고 `bot.py` 시스템 프롬프트 `<검색_규칙>`에 일반 규칙 3개를 추가했다 (API·headless 공통).
1. 매 질문마다 search_policy 를 최소 1번 새로 호출 (앞 턴 조항만 보고 답하지 않기) ← Opus S9
2. 생략·대명사가 있는 후속 질문은 직전 답변이 다룬 상황의 연장으로 해석 ← Haiku S1
3. 보장개시일·면책기간·부활·해지·납입처럼 공통 규정이 있는 쟁점은 특약 section 과 함께 "자동"으로도 검색 ← S8 크라운

**멀티턴 시나리오 31턴 (개선 전 → 후)** — `hl_{haiku,opus}_low.json` → `hl_{haiku,opus}_low_v2.json`

| 지표 | Haiku 5.5 | Opus 5.5 |
|---|---|---|
| 검색 적중 | 0.926 → **1.000** | 0.889 → **0.963** |
| 후속 질문 검색 적중 | 0.895 → **1.000** | 0.842 → **0.947** |
| 인용 적중 | 0.889 → **0.963** | 0.889 → **0.963** |
| 인용 유효율 | 0.993 → 1.000 | 1.000 → 1.000 |
| 검색 없이 답한 턴 | 1 → 0 | 2 → 0 |
| 턴당 응답 시간 | 11.3 → 10.2초 | 13.1 → 13.1초 |

**과적합 확인: 시나리오에 안 쓴 gold 질문 45개 (Haiku 단일턴)** — `hl_haiku_low_heldout_v1.json` → `_v2.json`

| 지표 | 개선 전 | 개선 후 |
|---|---|---|
| 검색 적중 / 인용 적중 | 1.000 / 1.000 | 0.978 / 0.978 (45개 중 q067 1개) |
| 인용 유효율 | 1.000 | 0.989 |

- 노린 턴(S1, S9, S8 크라운)은 모두 해결, 노리지 않은 Haiku S3 "교정 때문에 뽑은 것도?"도 적중.
- 규칙을 이 31턴의 실패를 보고 만들었으므로 시나리오 상승분에는 평가셋 맞춤 효과가 섞여 있다.
  별도 45문항은 원래 만점이라 개선 여지가 없었고, 1개 하락(q067)은 개선 전에도 겨우 걸리던 질문의 검색 편차로 보인다
  → "다른 질문을 망가뜨리지 않음" 정도로 해석.
- 각 조건 1회 실행. 31턴에서 1턴 ≈ 0.03 이라 작은 차이는 우연일 수 있다.
  개선 후 Haiku S4 첫 턴에서 1번 `error_max_structured_output_retries` 가 났으나 재실행 시 정상(일시 오류).

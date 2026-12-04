"""최종발표(챗봇) 슬라이드 PDF 생성: python exp/make_chatbot_slides.py"""
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

pdfmetrics.registerFont(TTFont("K", "C:/Windows/Fonts/malgun.ttf"))
pdfmetrics.registerFont(TTFont("KB", "C:/Windows/Fonts/malgunbd.ttf"))

W, H = 960, 540
INK = HexColor("#1F2937")
SUB = HexColor("#6B7280")
ACC = HexColor("#2563EB")
LIGHT = HexColor("#EFF4FF")
LINE = HexColor("#D1D5DB")
GOOD = HexColor("#059669")
BAD = HexColor("#DC2626")
USERBG = HexColor("#F3F4F6")

OUT = "박민호_보험상담챗봇_1204.pdf"
FOOT = "박민호 · 보험 상담 RAG 챗봇"
c = canvas.Canvas(OUT, pagesize=(W, H))
c.setTitle("보험 상담용 멀티턴 RAG 챗봇 - 박민호 최종발표")
c.setAuthor("박민호")
page = [0]


def header(title, kicker=""):
    page[0] += 1
    c.setFillColor(ACC)
    c.rect(0, H - 6, W, 6, stroke=0, fill=1)
    if kicker:
        c.setFont("KB", 16)
        c.drawString(56, H - 52, kicker)
    c.setFillColor(INK)
    c.setFont("KB", 34)
    c.drawString(56, H - 94, title)
    c.setFillColor(SUB)
    c.setFont("K", 10)
    c.drawRightString(W - 40, 22, f"{FOOT} · {page[0]}")


def wrap(text, font, size, width):
    out, cur = [], ""
    for ch in text:
        if pdfmetrics.stringWidth(cur + ch, font, size) > width:
            cut = cur.rfind(" ")
            if cut > len(cur) * 0.6:
                out.append(cur[:cut])
                cur = cur[cut + 1:] + ch
            else:
                out.append(cur)
                cur = ch
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def bullets(items, x=56, y=H - 150, size=20, gap=42):
    for it in items:
        sub = it.startswith("  ")
        t = it.strip()
        xx = x + (28 if sub else 0)
        c.setFillColor(SUB if sub else ACC)
        c.circle(xx + 4, y + 7, 3 if sub else 4.5, stroke=0, fill=1)
        c.setFillColor(SUB if sub else INK)
        c.setFont("K", size - 3 if sub else size)
        c.drawString(xx + 18, y, t)
        y -= gap - (6 if sub else 0)
    return y


def box(x, y, w, h, title, lines, fill=LIGHT, tcol=ACC, fs=16):
    c.setFillColor(fill)
    c.setStrokeColor(LINE)
    c.roundRect(x, y, w, h, 8, stroke=1, fill=1)
    c.setFillColor(tcol)
    c.setFont("KB", 18)
    c.drawString(x + 14, y + h - 30, title)
    c.setFillColor(INK)
    c.setFont("K", fs)
    yy = y + h - 58
    for ln in lines:
        c.drawString(x + 14, yy, ln)
        yy -= fs + 9


def arrow(x1, y, x2):
    c.setStrokeColor(SUB)
    c.setLineWidth(1.5)
    c.line(x1, y, x2 - 6, y)
    p = c.beginPath()
    p.moveTo(x2, y)
    p.lineTo(x2 - 8, y + 5)
    p.lineTo(x2 - 8, y - 5)
    p.close()
    c.setFillColor(SUB)
    c.drawPath(p, stroke=0, fill=1)


def table(cols, heads, rows, y, size=18, rowh=38, bold_last=False, hi_cols=()):
    c.setFillColor(LIGHT)
    c.rect(40, y - 12, W - 80, rowh + 4, stroke=0, fill=1)
    c.setFillColor(INK)
    c.setFont("KB", size)
    for x, t in zip(cols, heads):
        c.drawString(x, y + 2, t)
    y -= rowh
    for i, row in enumerate(rows):
        last = bold_last and i == len(rows) - 1
        for j, (x, t) in enumerate(zip(cols, row)):
            hi = j in hi_cols or last
            c.setFillColor(ACC if hi else INK)
            c.setFont("KB" if hi else "K", size)
            c.drawString(x, y, t)
        c.setStrokeColor(LINE)
        c.line(40, y - 12, W - 40, y - 12)
        y -= rowh
    return y


# 1. 표지
page[0] += 1
c.setFillColor(ACC)
c.rect(0, 0, 14, H, stroke=0, fill=1)
c.setFont("KB", 16)
c.drawString(70, 340, "2주차 개인 과제 · 최종발표")
c.setFillColor(INK)
c.setFont("KB", 40)
c.drawString(70, 285, "보험 상담용 멀티턴 RAG 챗봇")
c.setFillColor(SUB)
c.setFont("K", 22)
c.drawString(70, 240, "약관 검색(MRR@5 0.9447) 위에 Claude 도구 호출 · 근거 인용 답변")
c.setFillColor(INK)
c.setFont("K", 20)
c.drawString(70, 150, "박민호")
c.setFillColor(SUB)
c.drawString(70, 125, "2026. 12. 04")
c.showPage()

# 2. 과제 요구 → 구현
header("과제 항목별 구현", "개요")
rows = [
    ("멀티턴 대화", "대화 기록 유지 + 대명사·생략을 풀어 쓴 독립 검색어로 재작성"),
    ("근거 인용 답변", "문장마다 [n] + chunk_id·원문 인용, 원문 대조로 인용 검증"),
    ("Function calling", "search_policy(query, section) / read_clause(chunk_id)"),
    ("Structured Outputs", "answer · citations · answer_type · follow_ups · memo JSON 스키마"),
    ("Context Engineering", "고정 system 프롬프트, 짧은 XML 도구 결과, 상담 메모로 기록 압축"),
    ("평가 · 개선", "멀티턴 시나리오 11개(31턴) 자동 평가 → 실패 분석 → 규칙 추가"),
]
table([56, 300], ["과제 항목", "구현"], rows, y=H - 160, size=17, rowh=46)
c.showPage()

# 3. 구조
header("시스템 구조", "설계")
bw, bh, y0 = 200, 190, 220
xs = [30, 262, 494, 726]
boxes = [
    ("① 사용자", ["CLI / Streamlit 웹 UI", "구어체 질문", "\"그건요?\" 같은", "후속 질문"]),
    ("② Claude", ["질문 해석 · 검색어 재작성", "도구 호출 1~3회", "답변 + 인용을", "JSON으로 출력"]),
    ("③ 검색 도구 (MCP)", ["search_policy", "read_clause", "대회 파이프라인 재사용", "모델 1회 로딩 + 캐시"]),
    ("④ 검증 · 출력", ["chunk_id가 실제 검색", "결과에 있었는지", "인용문이 원문에 있는지", "exact/approx/bad"]),
]
for x, (t, ls) in zip(xs, boxes):
    box(x, y0, bw, bh, t, ls, fs=15)
for a, b in zip(xs, xs[1:]):
    arrow(a + bw + 4, y0 + bh / 2, b - 4)
c.setFillColor(INK)
c.setFont("K", 18)
c.drawString(56, 170, "• 검색기: BM25 + bge-m3 → ko-reranker (중간발표 파이프라인을 질문 1개 단위로 감쌈)")
c.drawString(56, 136, "• 백엔드 2종: Claude API (Opus 5.5) / 헤드리스 claude -p (Haiku 5.5, 기본값)")
c.drawString(56, 102, "• 헤드리스: 시스템 프롬프트 교체 · 내장 도구 끔 → 모델 입력을 우리 것만으로 제한")
c.showPage()

# 4. 대화 예시
header("대화 예시 (평가 시나리오 S1, 3번째 턴)", "데모")
y = 392
c.setFillColor(USERBG)
c.roundRect(40, y - 18, W - 80, 44, 8, stroke=0, fill=1)
c.setFillColor(INK)
c.setFont("KB", 17)
c.drawString(56, y, "사용자:  그렇게 끝난 계약은 몇 년 안에 되살릴 수 있어요?")
c.setFillColor(SUB)
c.setFont("K", 14)
c.drawString(56, y - 40, "(앞 턴: 보험료 미납 → 해지)   Claude가 만든 검색어:")
c.setFillColor(ACC)
c.setFont("KB", 15)
c.drawString(56, y - 62, "search_policy(\"보험료 연체로 해지된 계약의 부활(효력회복) 청약 가능 기간\", section=주계약)")
ans = ("해지된 날부터 3년 이내에 부활(효력회복)을 청약할 수 있습니다. 다만 해약환급금을 받지 않은 경우에 "
       "해당해야 하며, 회사가 승낙하면 연체보험료에 이자를 더해 내야 합니다[1]. 해지 전 발생한 보험금 "
       "지급사유를 이유로 부활을 거절하지 않습니다[2].")
c.setFillColor(LIGHT)
c.roundRect(40, 150, W - 80, 160, 8, stroke=0, fill=1)
c.setFillColor(INK)
c.setFont("KB", 16)
c.drawString(56, 284, "챗봇:")
c.setFont("K", 16)
yy = 260
for ln in wrap(ans, "K", 16, W - 120):
    c.drawString(56, yy, ln)
    yy -= 24
c.setFont("K", 13)
c.setFillColor(SUB)
c.drawString(56, 168, "※ 답변 일부 생략")
c.setFont("K", 14)
c.setFillColor(INK)
c.drawString(56, 122, "[1] c00261 · 주계약 제28조 (p.69)  \"계약자는 해지된 날부터 3년 이내에 … 부활(효력회복)을 청약할 수 있습니다.\"")
c.drawString(56, 98, "[2] c00263 · 주계약 제28조 (p.69)  \"이 때 회사는 해지 전 발생한 보험금 지급사유를 이유로 부활(효력회복)을 …\"")
c.setFillColor(GOOD)
c.setFont("KB", 15)
c.drawString(56, 64, "인용 검증: 2개 모두 exact (원문과 일치)   ·   정답 조항(q201) 검색 적중")
c.showPage()

# 5. Context Engineering
header("Context Engineering · 기록 관리", "설계")
box(40, 150, 430, 270, "모델이 보는 입력", [
    "• 고정 system 프롬프트 약 4.2K 토큰",
    "   역할 · 약관 구조 · 구어체↔약관 용어",
    "   · 검색/답변 규칙",
    "• 도구 결과: XML 태그 + 메타데이터",
    "   (섹션·조항 제목·페이지) 짧게",
    "• 섹션 이름은 enum → 잘못된 이름 차단",
    "• 검색 원문은 다음 턴에 넘기지 않음",
])
box(490, 150, 430, 270, "기록 압축 · 캐싱", [
    "• 매 턴 모델이 '상담 메모'를 갱신",
    "   (구조화 출력 필드 → 요약 호출 0회)",
    "• 원문 턴 6개 초과 시 메모로 접고",
    "   최근 2턴만 유지",
    "• 지난 블록은 처음 보낸 바이트 그대로",
    "   → 앞부분이 고정되어 캐시 적중",
    "• 캐시 적중률 63% → 76% (11턴 A/B)",
])
c.setFillColor(SUB)
c.setFont("K", 14)
c.drawString(56, 110, "API 버전: prompt caching + 서버 측 context editing(오래된 도구 결과 정리), thinking 블록은 그대로 재전송")
c.showPage()

# 6. 평가 결과
header("평가: 멀티턴 시나리오 31턴", "결과")
c.setFillColor(SUB)
c.setFont("K", 15)
c.drawString(56, 410, "11개 대화 · 후속 질문 19개 (대명사 · 생략 포함) · 정답은 대회 정답셋(gold) id · 범위 밖/모호 질문 2개")
cols = [56, 470, 700]
rows = [
    ("검색 적중 (기준선: 발화 그대로 검색 0.815)", "0.926", "0.889"),
    ("후속 질문 검색 적중 (기준선 0.737)", "0.895", "0.842"),
    ("인용 적중 / 인용 유효율", "0.889 / 0.993", "0.889 / 1.000"),
    ("범위 밖 · 모호 질문 처리", "2 / 2", "2 / 2"),
    ("턴당 도구 호출 / 응답 시간", "1.74회 / 11.3초", "1.03회 / 13.1초"),
]
table(cols, ["지표 (headless, effort low)", "Haiku 5.5", "Opus 5.5"], rows, y=360, size=17, rowh=42)
c.setFillColor(INK)
c.setFont("K", 16)
c.drawString(56, 110, "• 검색어 재작성 효과: 후속 질문 적중 0.737 → 0.895 (\"그게 붙은 계약은…\"처럼 특약명이 빠진 질문)")
c.drawString(56, 82, "• 차이 나는 턴이 1~2개라 모델 우열은 판단 보류 → 비용 · 속도 기준으로 Haiku를 기본값으로")
c.showPage()

# 7. 개선 사이클
header("실패 분석 → 검색 규칙 3개 추가", "개선")
box(40, 300, 880, 130, "틀린 턴에서 찾은 원인 → 일반 규칙으로", [
    "1. 앞 턴 조항만 보고 검색 없이 답함 (Opus S9)  →  매 질문 search_policy 최소 1회",
    "2. 생략된 후속 질문을 엉뚱하게 해석 (Haiku S1)  →  직전 답변 상황의 연장으로 해석",
    "3. 특약에만 검색, 공통 규정 놓침 (S8)  →  부활·해지·면책 등은 '자동' 섹션도 함께 검색",
], fs=16)
cols = [56, 470, 700]
rows = [
    ("검색 적중", "0.926 → 1.000", "0.889 → 0.963"),
    ("후속 질문 검색 적중", "0.895 → 1.000", "0.842 → 0.947"),
    ("인용 적중", "0.889 → 0.963", "0.889 → 0.963"),
    ("검색 없이 답한 턴", "1 → 0", "2 → 0"),
]
table(cols, ["31턴 (개선 전 → 후)", "Haiku 5.5", "Opus 5.5"], rows, y=255, size=17, rowh=36, hi_cols=(1, 2))
c.setFillColor(SUB)
c.setFont("K", 14)
c.drawString(56, 52, "과적합 확인: 시나리오에 안 쓴 gold 질문 45개(단일턴) 1.000 → 0.978 (1문항 차이) — 다른 질문을 망가뜨리지는 않음")
c.showPage()

# 8. 한계와 정리
header("한계와 정리", "마무리")
box(40, 150, 430, 270, "한계", [
    "• 규칙을 평가 31턴의 실패를 보고 만듦",
    "   → 상승분에 평가셋 맞춤 효과 섞임",
    "• 각 조건 1회 실행, 1턴 = 약 0.03",
    "   → 작은 차이는 우연일 수 있음",
    "• 자동 지표는 '정답 조항 찾았나'만 봄",
    "   → 답변 정답성 LLM 심사(--judge)와",
    "     API 키 버전은 크레딧 문제로 미검증",
], fill=HexColor("#FEF2F2"), tcol=BAD)
box(490, 150, 430, 270, "정리", [
    "• 대회 검색기를 도구로 감싸 챗봇에 재사용",
    "• 멀티턴의 핵심은 '검색어 재작성'",
    "   후속 질문 적중 0.737 → 1.000 (Haiku)",
    "• 모든 답변에 원문 인용 + 자동 검증",
    "   인용 유효율 1.000",
    "• 평가 → 실패 분석 → 규칙 → 재평가",
    "   사이클을 한 번 완주",
], fill=HexColor("#ECFDF5"), tcol=GOOD)
c.setFillColor(INK)
c.setFont("KB", 18)
c.drawString(56, 100, "코드: github.com/pmhllll12/policy-retrieval  (chatbot/ 폴더, README에 실행법 · 측정 기록)")
c.showPage()

c.save()
print("saved", OUT, page[0], "pages")

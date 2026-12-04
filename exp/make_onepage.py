"""최종발표 1페이지 요약 PDF: python exp/make_onepage.py"""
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

OUT = "박민호_최종발표_1페이지_1204.pdf"
c = canvas.Canvas(OUT, pagesize=(W, H))
c.setTitle("AI와 함께 만들며 배운 3가지 습관 - 박민호")
c.setAuthor("박민호")

c.setFillColor(ACC)
c.rect(0, H - 6, W, 6, stroke=0, fill=1)
c.setFont("KB", 15)
c.drawString(40, H - 44, "2주차 최종발표 · 보험 약관 RAG 검색 + 상담 챗봇")
c.setFillColor(INK)
c.setFont("KB", 30)
c.drawString(40, H - 84, "AI가 만들고, 나는 결과를 판단했다")
c.setFillColor(SUB)
c.setFont("K", 15)
c.drawString(40, H - 110, "코드와 모델 비교는 AI와 함께 했다. 결과를 보고 이해하면서 배운 3가지 습관")

cols = [
    ("① 채점 기준부터", "공부 비유: 서술형 채점 기준 확인", [
        ("한 일", ["'고객 의도 파악'을", "'맞는 약관 조항을 찾았나'", "라는 숫자로 바꿈"]),
        ("결과", ["이어지는 질문(\"그건요?\")", "적중 0.737 → 1.000"]),
    ], "셀 수 있어야 고칠 수 있다"),
    ("② 오답노트", "공부 비유: 틀린 문제의 원인 적기", [
        ("한 일", ["모델 교체(리랭커, Haiku↔Opus)", "는 거의 차이 없음", "→ 틀린 대화를 직접 읽어 봄"]),
        ("결과", ["원인: 앞 대화 무시 등 3가지", "→ 규칙 3개, 0.926 → 1.000"]),
    ], "원인을 알아야 고칠 곳이 보인다"),
    ("③ 점수 의심", "공부 비유: 답지 보고 푼 모의고사", [
        ("한 일", ["1.000은 같은 문제로 다시 잰", "점수라고 인정", "→ 처음 보는 질문 45개로 확인"]),
        ("결과", ["다른 질문을 망가뜨리진 않음", "(1.000 → 0.978) · 한계 공개"]),
    ], "한계를 먼저 말해야 믿어 준다"),
]
bw, gap, top, bh = 280, 20, H - 132, 300
for i, (title, analogy, parts, why) in enumerate(cols):
    x = 40 + i * (bw + gap)
    y = top - bh
    c.setFillColor(LIGHT)
    c.setStrokeColor(LINE)
    c.roundRect(x, y, bw, bh, 8, stroke=1, fill=1)
    c.setFillColor(ACC)
    c.setFont("KB", 20)
    c.drawString(x + 14, top - 32, title)
    c.setFillColor(SUB)
    c.setFont("K", 12.5)
    c.drawString(x + 14, top - 52, analogy)
    yy = top - 82
    for label, lines in parts:
        c.setFillColor(INK)
        c.setFont("KB", 14)
        c.drawString(x + 14, yy, label)
        c.setFont("K", 14)
        for ln in lines:
            c.drawString(x + 58, yy, ln)
            yy -= 21
        yy -= 10
    c.setStrokeColor(LINE)
    c.line(x + 14, y + 48, x + bw - 14, y + 48)
    c.setFillColor(GOOD)
    c.setFont("KB", 15)
    c.drawString(x + 14, y + 20, "→ " + why)

c.setFillColor(INK)
c.setFont("KB", 18)
c.drawString(40, 70, "AI는 코드를 대신 짜 줄 수 있지만, 무엇을 잴지 · 왜 틀렸는지 · 믿어도 되는지는 사람이 판단한다.")
c.setFillColor(SUB)
c.setFont("K", 11)
c.drawString(40, 40, "평가: 멀티턴 상담 시나리오 31턴 (headless, effort low, 각 조건 1회 실행) · 처음 보는 질문 45개 · 코드 github.com/pmhllll12/policy-retrieval")
c.drawRightString(W - 40, 22, "박민호 · 2026. 12. 04")
c.showPage()
c.save()
print("saved", OUT)

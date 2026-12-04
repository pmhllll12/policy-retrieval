"""최종발표 1페이지 요약 PDF (쉬운 말 버전): python exp/make_onepage.py"""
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
NOTE = HexColor("#FFF7E6")

OUT = "박민호_최종발표_1페이지_1204.pdf"
c = canvas.Canvas(OUT, pagesize=(W, H))
c.setTitle("AI와 함께 만들며 배운 3가지 습관 - 박민호")
c.setAuthor("박민호")


def wrap(text, font, size, width):
    words, out, cur = text.split(" "), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if pdfmetrics.stringWidth(t, font, size) > width and cur:
            out.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        out.append(cur)
    return out


c.setFillColor(ACC)
c.rect(0, H - 6, W, 6, stroke=0, fill=1)
c.setFont("KB", 14)
c.drawString(40, H - 40, "2주차 최종발표 · 보험 약관에서 답을 찾아 주는 상담 챗봇")
c.setFillColor(INK)
c.setFont("KB", 28)
c.drawString(40, H - 76, "AI가 만들고, 나는 결과를 판단했다")
c.setFillColor(SUB)
c.setFont("K", 14)
c.drawString(40, H - 100, "챗봇은 AI와 함께 만들었다. 나는 결과를 보면서 '공부 잘하는 사람의 3가지 습관'이 AI 개발에도 똑같이 필요하다는 걸 배웠다.")

cols = [
    ("① 채점 기준부터 정하기",
     "시험 전에 채점 방식부터 확인하기",
     "'챗봇이 질문을 잘 이해했나?'는 셀 수가 없다. 그래서 '질문에 맞는 약관 조항을 찾아왔나?'로 바꿔서 숫자로 셀 수 있게 했다.",
     "\"그건요?\"처럼 앞 대화에 이어지는 질문 19개 중 질문을 그대로 검색하면 14개, 챗봇이 앞 대화를 보고 풀어 쓰면 19개 모두 맞는 조항을 찾았다.",
     "셀 수 있어야 좋아졌는지 안다"),
    ("② 오답노트 쓰기",
     "틀린 문제를 다시 보고 원인 적기",
     "AI 모델을 더 좋은 것으로 바꿔 봐도 점수는 거의 같았다. 그래서 틀린 대화를 하나씩 직접 읽어 봤다. 챗봇이 앞 대화를 잊고 마지막 말만 보고 답한 것이 원인이었다.",
     "이런 원인 3가지를 고치니 27문제 중 25개 → 27개 모두 맞았다.",
     "원인을 알아야 제대로 고친다"),
    ("③ 내 점수 의심하기",
     "답지 보고 푼 모의고사 점수는 안 믿기",
     "만점은 틀린 문제를 보고 고친 뒤 같은 문제로 다시 잰 점수다. 그래서 처음 보는 질문 45개로 다시 시험을 봤다.",
     "45개 중 44개를 맞혔다. '다른 질문을 망가뜨리지는 않았다'까지만 말할 수 있다.",
     "한계를 먼저 말해야 믿어 준다"),
]
bw, gap, top, bh = 280, 20, H - 118, 342
FS = 13.5
for i, (title, analogy, did, result, lesson) in enumerate(cols):
    x = 40 + i * (bw + gap)
    y = top - bh
    c.setFillColor(LIGHT)
    c.setStrokeColor(LINE)
    c.roundRect(x, y, bw, bh, 8, stroke=1, fill=1)
    c.setFillColor(ACC)
    c.setFont("KB", 19)
    c.drawString(x + 14, top - 30, title)
    # 비유
    c.setFillColor(NOTE)
    c.roundRect(x + 10, top - 70, bw - 20, 28, 5, stroke=0, fill=1)
    c.setFillColor(INK)
    c.setFont("K", 12.5)
    c.drawString(x + 18, top - 61, "비유: " + analogy)
    yy = top - 94
    for label, text in (("우리가 한 일", did), ("결과", result)):
        c.setFillColor(ACC)
        c.setFont("KB", FS)
        c.drawString(x + 14, yy, label)
        yy -= 20
        c.setFillColor(INK)
        c.setFont("K", FS)
        for ln in wrap(text, "K", FS, bw - 28):
            c.drawString(x + 14, yy, ln)
            yy -= 19
        yy -= 8
    c.setStrokeColor(LINE)
    c.line(x + 14, y + 44, x + bw - 14, y + 44)
    c.setFillColor(GOOD)
    c.setFont("KB", 15)
    c.drawString(x + 14, y + 18, "배운 점: " + lesson)

c.setFillColor(INK)
c.setFont("KB", 16)
c.drawString(40, 46, "AI는 코드를 대신 만들어 준다. 하지만 무엇으로 평가할지 · 왜 틀렸는지 · 점수를 믿어도 되는지는 내가 판단한다.")
c.setFillColor(SUB)
c.setFont("K", 10)
c.drawString(40, 20, "숫자는 실제 평가 결과 (상담 대화 11개 · 질문 31개, 처음 보는 질문 45개) · 코드 github.com/pmhllll12/policy-retrieval")
c.drawRightString(W - 40, 20, "박민호 · 2026. 12. 04")
c.showPage()
c.save()
print("saved", OUT)

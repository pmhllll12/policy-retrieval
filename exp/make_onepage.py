"""최종발표 1페이지 요약 PDF (쉬운 말 버전): python exp/make_onepage.py"""
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

pdfmetrics.registerFont(TTFont("K", "C:/Windows/Fonts/malgun.ttf"))
pdfmetrics.registerFont(TTFont("KB", "C:/Windows/Fonts/malgunbd.ttf"))

W, H = 960, 1388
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
     "고친 뒤 같은 문제로 다시 채점하니 만점. 하지만 답을 알고 푼 점수라서, 한 번도 안 본 새 질문 45개로 다시 시험을 봤다.",
     "45개 중 44개를 맞혔다. 원래 다 맞던 문제라 '더 잘하게 됐다'가 아니라 '고쳐도 안 망가졌다'까지만 말할 수 있다.",
     "좋은 점수도 먼저 의심한다"),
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

# ①을 쉽게 보기: 대회 채점 기준과 예시 (이해를 돕기 위해 만든 예시)
BAD = HexColor("#DC2626")
top2 = H - 472
SH = 272  # 예시 칸 높이
c.setStrokeColor(LINE)
c.setFillColor(HexColor("#FFFFFF"))
c.roundRect(40, top2 - SH, W - 80, SH, 8, stroke=1, fill=1)
c.setFillColor(ACC)
c.setFont("KB", 17)
c.drawString(54, top2 - 26, "①을 쉽게 보면: 대회는 무엇을 '맞았다'고 쳤나")
c.setFillColor(INK)
c.setFont("K", 13.5)
c.drawString(54, top2 - 50, "1. 제출한 조각은 앞 500자만 본다.")
c.drawString(54, top2 - 70, "2. 그 500자 안에 정답 문장이 70% 이상 들어 있어야 맞은 걸로 친다.")

c.setFillColor(SUB)
c.setFont("KB", 12)
c.drawString(54, top2 - 98, "예시 (이해를 돕기 위해 만든 예시)")
c.setFillColor(INK)
c.setFont("K", 13)
c.drawString(54, top2 - 118, "질문:")
c.drawString(54, top2 - 138, "정답 문장:")
c.setFont("KB", 13)
c.drawString(130, top2 - 118, "\"해지된 계약은 몇 년 안에 되살릴 수 있어요?\"")
c.drawString(130, top2 - 138, "\"계약자는 해지된 날부터 3년 이내에 부활을 청약할 수 있습니다.\"")

# 표
tx = [54, 120, 640, 790]
tw = W - 54 - 54
ty = top2 - 170
c.setFillColor(LIGHT)
c.rect(54, ty - 6, tw, 24, stroke=0, fill=1)
c.setFillColor(INK)
c.setFont("KB", 12.5)
for x, t in zip(tx, ["", "조각 내용 (500자 끝부분)", "정답 문장이 들어간 정도", "결과"]):
    c.drawString(x + 6, ty + 2, t)
rows = [
    ("조각 A", [("\"…제28조 부활. 계약자는 해지된 날부터 3년\" ", "K"), ("(여기서 잘림)", "KB")], "절반쯤", "0점", BAD),
    ("조각 B", [("\"제28조 부활. 계약자는 해지된 날부터 3년 이내에 부활을 청약할 수 있습니다. …\"", "K")], "전부", "정답", GOOD),
]
y = ty - 28
for name, parts, cov, res, col in rows:
    c.setFillColor(INK)
    c.setFont("K", 12.5)
    c.drawString(tx[0] + 6, y + 2, name)
    xx = tx[1] + 6
    for t, f in parts:
        c.setFont(f, 12.5)
        c.drawString(xx, y + 2, t)
        xx += pdfmetrics.stringWidth(t, f, 12.5)
    c.setFont("K", 12.5)
    c.drawString(tx[2] + 6, y + 2, cov)
    c.setFillColor(col)
    c.setFont("KB", 13)
    c.drawString(tx[3] + 6, y + 2, res)
    c.setStrokeColor(LINE)
    c.line(54, y - 8, W - 54, y - 8)
    y -= 28
c.setFillColor(GOOD)
c.setFont("KB", 13)
c.drawString(54, y - 4, "→ 둘 다 맞는 조항인데 A는 문장이 잘려서 0점. 그래서 목표를 '답 문장이 잘리지 않은 조각을 1등으로'로 바꿨다.")



def strip_box(top, title):
    c.setStrokeColor(LINE)
    c.setFillColor(HexColor("#FFFFFF"))
    c.roundRect(40, top - SH, W - 80, SH, 8, stroke=1, fill=1)
    c.setFillColor(ACC)
    c.setFont("KB", 17)
    c.drawString(54, top - 26, title)


def grid(top, xs, head, rows, size=12.5, lh=17, head_fill=True):
    """xs: 열 시작 x 목록. rows: [[(text, font, color), ...], ...]. 반환: 표 아래 y"""
    right = W - 54
    widths = [b - a - 12 for a, b in zip(xs, xs[1:] + [right])]
    y = top
    if head:
        c.setFillColor(LIGHT)
        c.rect(54, y - 6, right - 54, 24, stroke=0, fill=1)
        c.setFillColor(INK)
        c.setFont("KB", size)
        for x, t in zip(xs, head):
            c.drawString(x + 6, y + 2, t)
        y -= 26
    for row in rows:
        cells = [wrap(t, f, size, w) for (t, f, _), w in zip(row, widths)]
        n = max(len(cl) for cl in cells)
        for x, cl, (_, f, col) in zip(xs, cells, row):
            c.setFillColor(col)
            c.setFont(f, size)
            for k, ln in enumerate(cl):
                c.drawString(x + 6, y + 2 - lh * k, ln)
        y -= lh * (n - 1)
        c.setStrokeColor(LINE)
        c.line(54, y - 8, right, y - 8)
        y -= 26
    return y


# ② 예시: 실제 오답노트 한 장 (평가 시나리오 S1, Haiku 5.5, 규칙 추가 전)
top3 = top2 - SH - 12
strip_box(top3, "②를 쉽게 보면: 오답노트 한 장 (실제 사례: 평가 대화 S1)")
c.setFillColor(HexColor("#F3F4F6"))
c.roundRect(54, top3 - 112, W - 108, 72, 6, stroke=0, fill=1)
dlg = [("고객: 보험료를 계속 못 내면 계약이 어떻게 돼요?", "   →  챗봇: 해지됩니다. (요약)", INK),
       ("고객: 그렇게 끝난 계약은 몇 년 안에 되살릴 수 있어요?", "   →  챗봇: 3년 이내에 부활할 수 있습니다. (요약)", INK),
       ("고객: 그때 특약은 따로 말 안 하면 어떻게 돼요?", "   ←  여기서 틀림", BAD)]
yy = top3 - 58
for q, a, col in dlg:
    c.setFillColor(INK)
    c.setFont("K", 12.5)
    c.drawString(66, yy, q)
    c.setFillColor(SUB if col is INK else BAD)
    c.setFont("KB" if col is BAD else "K", 12.5)
    c.drawString(66 + pdfmetrics.stringWidth(q, "K", 12.5), yy, a)
    yy -= 21
K_, KB_ = "K", "KB"
y = grid(top3 - 136, [54, 190], None, [
    [("고객이 물은 것", KB_, INK), ("계약을 되살릴 때 특약도 같이 살아나나?", K_, INK)],
    [("챗봇이 한 것", KB_, INK), ("'따로 말 안 하면'을 '가입할 때 알려야 할 의무' 이야기로 착각해서 엉뚱한 조항을 찾음", K_, INK)],
    [("왜 틀렸나", KB_, INK), ("앞 대화(계약 되살리기 이야기)를 무시하고 마지막 문장만 보고 해석함", K_, INK)],
    [("고친 방법", KB_, INK), ("규칙 추가: \"생략된 질문은 바로 앞 답변에서 이야기하던 상황의 연장으로 해석하라\"", KB_, ACC)],
])
c.setFillColor(GOOD)
c.setFont("KB", 13)
c.drawString(54, top3 - SH + 16, "→ 'S1 정답은 이 조항'이 아니라 일반 규칙으로 고쳐서 비슷한 질문 모두에 통하게 했다.")

# ③ 예시: 만점이 나온 과정 (실제 숫자, Haiku 5.5 headless 평가 기록)
top4 = top3 - SH - 12
strip_box(top4, "③을 쉽게 보면: 만점은 어떻게 나왔고, 왜 의심했나 (실제 숫자)")
c.setFillColor(SUB)
c.setFont("K", 12)
c.drawString(54, top4 - 46, "시험: 상담 대화 11개 속 질문 중 정답 조항이 정해진 27개 · 채점: 챗봇이 정답 조항을 찾아왔나")
y = grid(top4 - 74, [54, 200, 640], ["순서", "무엇을", "결과"], [
    [("① 첫 시험", KB_, INK), ("27개 질문", K_, INK), ("25개 정답", K_, INK)],
    [("② 오답노트", KB_, INK), ("틀린 2개를 보고 규칙 3개 추가", K_, INK), ("—", K_, SUB)],
    [("③ 같은 시험 다시", KB_, BAD), ("같은 27개 질문", K_, INK), ("27개 정답 = 만점 ← 답지 본 점수", KB_, BAD)],
    [("④ 새 시험", KB_, GOOD), ("처음 보는 45개 질문", K_, INK), ("44개 정답 (고치기 전에도 45개 정답)", KB_, GOOD)],
], lh=16)
c.setFont("K", 12.5)
c.setFillColor(BAD)
c.drawString(60, y - 2, "X  \"새 문제도 더 잘하게 됐다\" → 원래 다 맞던 문제라 알 수 없음")
c.setFillColor(GOOD)
c.drawString(60, y - 22, "O  \"고쳐도 다른 문제를 망가뜨리지는 않았다\" → 여기까지만 말할 수 있음")
c.setFillColor(GOOD)
c.setFont("KB", 13)
c.drawString(54, top4 - SH + 16, "→ 좋은 점수가 나와도 '답지를 봤나?'부터 묻고, 한계는 발표 자료에 직접 적었다.")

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

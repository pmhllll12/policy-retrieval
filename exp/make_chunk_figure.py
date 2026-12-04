"""약관을 조각으로 자르는 방법 그림: python exp/make_chunk_figure.py
실제 데이터(chunks.json의 주계약 제20조, c00215~c00219) 위치를 그대로 그림."""
import fitz
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

pdfmetrics.registerFont(TTFont("K", "C:/Windows/Fonts/malgun.ttf"))
pdfmetrics.registerFont(TTFont("KB", "C:/Windows/Fonts/malgunbd.ttf"))

W, H = 960, 600
INK = HexColor("#1F2937")
SUB = HexColor("#6B7280")
ACC = HexColor("#2563EB")
LIGHT = HexColor("#EFF4FF")
LINE = HexColor("#D1D5DB")
GOOD = HexColor("#059669")
BAD = HexColor("#DC2626")
ANS = HexColor("#F59E0B")

PDF = "조각자르기_그림.pdf"
PNG = "조각자르기_그림.png"
c = canvas.Canvas(PDF, pagesize=(W, H))

N = 792            # 제20조 전체 글자 수
X0, XW = 210, 710  # 막대 그리는 가로 범위
sx = lambda i: X0 + XW * i / N

# 문장 경계 (parse.py make_windows 가 쓰는 경계와 같은 위치)
sents = [
    (0, 137, "① 바꿀 수 있는 것"),
    (137, 254, "② 수익자 변경"),
    (254, 468, "③ 수익자 변경 조건"),
    (468, 534, "④ 감액"),
    (534, 696, "해약환급금 지급"),
    (696, 792, "⑤ 계약자 변경"),
]
ANSWER = (468, 534)  # 예시 정답 문장

# 제목
c.setFillColor(ACC)
c.rect(0, H - 6, W, 6, stroke=0, fill=1)
c.setFillColor(INK)
c.setFont("KB", 26)
c.drawString(40, H - 46, "약관 조각은 이렇게 잘랐습니다")
c.setFillColor(SUB)
c.setFont("K", 14)
c.drawString(40, H - 70, "AI가 아니라 정해진 규칙(코드 parse.py)으로 자름 · 예시: 주계약 제20조 (계약내용의 변경 등), 792자")

# 1) 순서
steps = ["① 약관 PDF에서 글자 읽기", "② 조항(제○조) 단위로 나누기", "③ 500자가 넘으면 겹치게 자르기", "→ 조각 1,401개"]
x = 40
for i, s in enumerate(steps):
    w = pdfmetrics.stringWidth(s, "KB", 13) + 24
    c.setFillColor(LIGHT if i < 3 else HexColor("#ECFDF5"))
    c.setStrokeColor(LINE)
    c.roundRect(x, H - 112, w, 28, 6, stroke=1, fill=1)
    c.setFillColor(ACC if i < 3 else GOOD)
    c.setFont("KB", 13)
    c.drawString(x + 12, H - 102, s)
    x += w + 14


def bar(y, a, b, fill, label="", lcol=INK, h=24, bold=False):
    c.setFillColor(fill)
    c.setStrokeColor(HexColor("#FFFFFF"))
    c.rect(sx(a), y, sx(b) - sx(a), h, stroke=1, fill=1)
    if label:
        c.setFillColor(lcol)
        c.setFont("KB" if bold else "K", 11.5)
        c.drawString(sx(a) + 5, y + 8, label)


def answer_box(y, h):
    c.setStrokeColor(ANS)
    c.setLineWidth(2.5)
    c.setDash(5, 3)
    c.rect(sx(ANSWER[0]), y - 4, sx(ANSWER[1]) - sx(ANSWER[0]), h + 8, stroke=1, fill=0)
    c.setDash()
    c.setLineWidth(1)


# 2) 원문: 문장 단위
y = 410
c.setFillColor(INK)
c.setFont("KB", 15)
c.drawString(40, y + 6, "제20조 원문")
palette = ["#E5E7EB", "#DBEAFE", "#E0E7FF", "#FDE68A", "#DBEAFE", "#E0E7FF"]
for (a, b, t), col in zip(sents, palette):
    bar(y, a, b, HexColor(col), t, h=26)
answer_box(y, 26)
c.setFillColor(ANS)
c.setFont("KB", 12)
c.drawString(sx(ANSWER[0]) - 60, y + 38, "정답 문장 (예시): 가입금액을 줄이면 그 부분은 해지로 본다")
c.setFillColor(SUB)
c.setFont("K", 11)
for i in (0, 500, 792):
    c.drawCentredString(sx(i), y - 16, f"{i}자")

# 3) 만약: 겹치지 않게 500자씩
y = 315
c.setFillColor(BAD)
c.setFont("KB", 15)
c.drawString(40, y + 30, "만약 그냥 500자씩 자르면")
c.setFillColor(SUB)
c.setFont("K", 12)
c.drawString(40, y + 12, "(쓰지 않은 방법)")
bar(y, 0, 500, HexColor("#F3F4F6"), "조각 1 (0~500자)")
bar(y - 30, 500, 792, HexColor("#F3F4F6"), "조각 2 (500~792자)")
answer_box(y - 30, 54)
c.setStrokeColor(BAD)
c.setLineWidth(2)
c.line(sx(500), y - 38, sx(500), y + 32)
c.setLineWidth(1)
c.setFillColor(BAD)
c.setFont("KB", 12.5)
c.drawString(sx(0), y - 58, "→ 정답 문장(66자)이 32자 / 34자로 나뉨. 어느 조각도 70%를 못 덮어서 0점")

# 4) 실제: 문장 시작점마다 새 조각, 겹침 허용
y = 198
c.setFillColor(GOOD)
c.setFont("KB", 15)
c.drawString(40, y + 30, "실제로 쓴 방법")
c.setFillColor(SUB)
c.setFont("K", 12)
c.drawString(40, y + 12, "문장 시작점마다 새 조각")
c.drawString(40, y - 4, "최대 500자, 겹쳐도 OK")
wins = [("c00215", 0, 467, "#BFDBFE"), ("c00216", 54, 533, "#A7F3D0"), ("c00217", 107, 603, "#A7F3D0"),
        ("c00218", 254, 695, "#A7F3D0"), ("c00219", 401, 792, "#A7F3D0")]
for k, (cid, a, b, col) in enumerate(wins):
    bar(y - 26 * k, a, b, HexColor(col), f"{cid} ({a}~{b}자)", bold=True, h=21)
answer_box(y - 104, 125)
c.setFillColor(GOOD)
c.setFont("KB", 12.5)
c.drawString(40, y - 40, "→ 정답 문장이")
c.drawString(40, y - 58, "c00216~c00219에 통째로")

# 하단 요약
c.setFillColor(INK)
c.setFont("KB", 15)
c.drawString(40, 40, "핵심: 같은 문장이 여러 조각에 중복되더라도, 어떤 정답 문장이든 최소 한 조각에는 잘리지 않고 통째로 들어가게 했다.")
c.setFillColor(SUB)
c.setFont("K", 10)
c.drawString(40, 18, "대회 채점: 조각의 앞 500자 안에 정답 문장 글자의 70% 이상이 있어야 정답 · 위 위치는 chunks.json 실제 값")
c.showPage()
c.save()
fitz.open(PDF)[0].get_pixmap(dpi=150).save(PNG)
print("saved", PDF, PNG)

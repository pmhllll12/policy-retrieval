"""발표 슬라이드 PDF 생성: python exp/make_slides.py"""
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

OUT = "박민호_보험약관RAG_1202.pdf"
c = canvas.Canvas(OUT, pagesize=(W, H))
c.setTitle("보험 약관 RAG - 박민호 중간발표")
c.setAuthor("박민호")
page = [0]


def header(title, kicker=""):
    page[0] += 1
    c.setFillColor(ACC)
    c.rect(0, H - 6, W, 6, stroke=0, fill=1)
    if kicker:
        c.setFillColor(ACC)
        c.setFont("KB", 16)
        c.drawString(56, H - 52, kicker)
    c.setFillColor(INK)
    c.setFont("KB", 34)
    c.drawString(56, H - 94, title)
    c.setFillColor(SUB)
    c.setFont("K", 10)
    c.drawRightString(W - 40, 22, f"박민호 · 보험 약관 RAG · {page[0]}")


def bullets(items, x=56, y=H - 150, size=21, gap=44, width=None):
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


def box(x, y, w, h, title, lines, fill=LIGHT, tcol=ACC, fs=17):
    c.setFillColor(fill)
    c.setStrokeColor(LINE)
    c.roundRect(x, y, w, h, 8, stroke=1, fill=1)
    c.setFillColor(tcol)
    c.setFont("KB", 18)
    c.drawString(x + 14, y + h - 30, title)
    c.setFillColor(INK)
    c.setFont("K", fs)
    yy = y + h - 60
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


# 1. 표지
page[0] += 1
c.setFillColor(ACC)
c.rect(0, 0, 14, H, stroke=0, fill=1)
c.setFillColor(ACC)
c.setFont("KB", 16)
c.drawString(70, 340, "2주차 개인 과제 · 중간발표")
c.setFillColor(INK)
c.setFont("KB", 40)
c.drawString(70, 285, "보험 약관 근거 검색 RAG")
c.setFillColor(SUB)
c.setFont("K", 22)
c.drawString(70, 240, "하이브리드 검색 + 리랭커 + LLM 재정렬로 MRR@5 0.9126 → 0.9447")
c.setFillColor(INK)
c.setFont("K", 20)
c.drawString(70, 150, "박민호")
c.setFillColor(SUB)
c.drawString(70, 125, "2026. 12. 02")
c.showPage()

# 2. 과제와 평가
header("과제와 평가 방식", "문제 정의")
bullets([
    "질문 250개 → 약관에서 근거 passage를 최대 5개 순서대로 제출",
    "지표: MRR@5 (주 지표), Hit@1, Hit@5",
    "채점 방식에서 얻은 핵심 단서",
    "  passage는 앞 500자만 봄",
    "  정답 근거 문장의 글자 bigram을 70% 이상 덮어야 정답",
    "  → 비슷한 조항이어도 답 문장이 잘리면 0점",
    "그래서 목표를 \"관련 조항 찾기\"가 아니라",
    "  \"답 문장이 통째로 들어간 500자 창을 1등으로\"로 잡음",
], gap=48)
c.showPage()

# 3. 파이프라인
header("검색 파이프라인", "설계")
bw, bh, y0 = 172, 200, 205
xs = [22, 210, 398, 586, 774]
boxes = [
    ("① 청킹", ["약관 → 1,401개 창", "500자 이하", "문장 경계에서 시작", "겹치게 슬라이딩"]),
    ("② 라우팅", ["질문 속 특약명 →", "해당 섹션 가중", "없으면 주계약/", "별첨 쪽 우선"]),
    ("③ 1차 검색", ["BM25 (Kiwi 형태소)", "+ bge-m3 임베딩", "RRF로 결합", "후보 40개"]),
    ("④ 리랭킹", ["ko-reranker", "(cross-encoder)", "× 섹션 가중치", "+ 질의 확장"]),
    ("⑤ 최종 선택", ["겹치는 창 제거", "상위 10개 후보", "→ LLM 재정렬", "→ 상위 5개 제출"]),
]
for x, (t, ls) in zip(xs, boxes):
    box(x, y0, bw, bh, t, ls, fs=15)
for a, b in zip(xs, xs[1:]):
    arrow(a + bw + 4, y0 + bh / 2, b - 4)
c.setFillColor(INK)
c.setFont("K", 19)
c.drawString(56, 160, "• 리랭커는 bge-reranker-v2-m3와 비교 후 ko-reranker 채택")
c.drawString(56, 126, "• 검증: 직접 만든 정답셋 87문항 (본셋 + 홀드아웃)으로 대회 채점 방식을 재현해 평가")
c.drawString(56, 92, "• 후보 10개 안에 정답이 들어오는 비율: 86 / 87")
c.showPage()

# 4. 실패 분석
header("틀린 문항을 직접 열어 보니", "실패 분석")
box(40, 224, 430, 186, "유형 A · 창이 답 문장을 자름", [
    "맞는 조항을 찾았지만 500자 창이",
    "답 문장 중간에서 시작/끝남",
    "→ bigram 커버리지 70% 미달로 0점",
    "→ 같은 조항의 다른 창이 정답",
])
box(490, 224, 430, 186, "유형 B · 일상어 질문", [
    "\"이익 나눠주는 돈\" = 배당금",
    "\"되살리다\" = 부활(효력회복)",
    "\"그만두다\" = 해지",
    "→ 리랭커가 약관 용어와 연결 못 함",
])
c.setFillColor(INK)
c.setFont("KB", 20)
c.drawString(56, 192, "시도해 본 개선")
rows = [
    ("질의 확장 (일상어 → 약관 용어 추가)", "+0.005", GOOD),
    ("문장 머리 가중치 / 리랭커 2개 앙상블 / 점수 융합", "효과 없음", BAD),
    ("상위 10개를 LLM이 다시 읽고 재정렬", "+0.032", GOOD),
]
y = 158
for t, v, col in rows:
    c.setFillColor(INK)
    c.setFont("K", 18)
    c.drawString(70, y, "• " + t)
    c.setFillColor(col)
    c.setFont("KB", 18)
    c.drawRightString(W - 60, y, v)
    y -= 34
c.setFillColor(SUB)
c.setFont("K", 14)
c.drawString(70, y + 6, "(질의 확장은 로컬 검증셋, LLM 재정렬은 리더보드 MRR@5 기준 변화)")
c.showPage()

# 5. LLM 재정렬
header("LLM 재정렬 단계", "핵심 개선")
bullets([
    "점수가 애매한 문항 (1위 점수 < 0.5 또는 1·2위 차이 < 0.05) 165개 선별",
    "후보 10개를 Claude가 읽고 \"답 문장이 통째로, 앞쪽에 있는 창\"을 1등으로 재정렬",
    "  질문이 특정 특약을 가리키면 그 특약 조항 우선",
    "  등급·장해 질문은 등급 제목과 기준이 함께 있는 창 우선",
    "후보 10개에 정답이 아예 없으면 약관 원문 청크를 직접 찾아 삽입",
    "  예) 강제집행 해지 후 \"수익자는 15일 이내 절차 이행\" 항이 모든 후보에서 빠짐",
    "같은 조항이 특약마다 반복되면 상위 5개 안의 중복 창 제거",
    "교훈: 정답 구절이 들어 있어도 문장이 66%만 덮이면 0점 → 문장 단위로 확인",
], gap=45, size=19)
c.showPage()

# 6. 결과
header("리더보드 결과", "결과")
cols = [56, 520, 660, 800, 900]
heads = ["제출 버전", "MRR@5", "Hit@1", "Hit@5", ""]
c.setFillColor(LIGHT)
c.rect(40, 372, W - 80, 44, stroke=0, fill=1)
c.setFillColor(INK)
c.setFont("KB", 19)
for x, t in zip(cols, heads):
    c.drawString(x, 392, t)
data = [
    ("하이브리드 검색 + 리랭커 (기존)", "0.9126", "-", "-"),
    ("+ LLM 재정렬 60문항", "0.9301", "0.8920", "0.9720"),
    ("+ LLM 재정렬 165문항", "0.9401", "0.9120", "0.9720"),
    ("+ 나머지 85문항 검토 · 누락 근거 삽입", "0.9447", "0.9160", "0.9760"),
]
y = 345
for i, row in enumerate(data):
    last = i == len(data) - 1
    c.setFillColor(ACC if last else INK)
    c.setFont("KB" if last else "K", 19)
    for x, t in zip(cols, row):
        c.drawString(x, y, t)
    c.setStrokeColor(LINE)
    c.line(40, y - 14, W - 40, y - 14)
    y -= 46
c.setFillColor(INK)
c.setFont("KB", 24)
c.drawString(56, 120, "MRR@5  0.9126 → 0.9447  (+0.032)")
c.setFillColor(SUB)
c.setFont("K", 15)
c.drawString(56, 88, "로컬 검증 87문항: MRR 0.895 → 0.952 (일부 문항은 정답 라벨을 본 뒤 수정해 실제보다 높게 나옴)")
c.showPage()

# 7. 한계와 다음 계획
header("한계와 최종 발표까지 계획", "다음 단계")
box(40, 140, 430, 270, "한계", [
    "• 재정렬을 세션에서 수동으로 진행",
    "   → 재현성·확장성이 낮음",
    "• 정답 라벨이 있는 문항이 87개뿐",
    "   → 라벨 없는 문항은 검증 불가",
    "• 일부 수정은 정답 라벨을 보고 함",
    "   → 로컬 점수가 낙관적",
    "• Hit@5 0.976: 검색 단계 누락이 남음",
], fill=HexColor("#FEF2F2"), tcol=BAD)
box(490, 140, 430, 270, "최종 발표(12/4)까지", [
    "• LLM 재정렬을 API 스크립트로 자동화",
    "   (llm_rerank.py 작성 완료)",
    "• 일상어 → 약관 용어 질의 변환으로",
    "   1차 검색 recall 개선",
    "• 창을 문장 단위로 다시 잘라",
    "   \"답 문장 잘림\" 자체를 줄이기",
    "• 라벨을 본 수정과 안 본 수정 분리 평가",
], fill=HexColor("#ECFDF5"), tcol=GOOD)
c.setFillColor(INK)
c.setFont("KB", 20)
c.drawString(56, 96, "정리: 검색 품질의 병목은 \"조항 찾기\"보다 \"답 문장이 온전한 창 고르기\"")
c.showPage()

c.save()
print("saved", OUT, page[0], "pages")

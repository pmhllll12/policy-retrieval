"""policy.pdf -> chunks.json

- 섹션(주계약/특약/별첨): 페이지 하단의 특약명으로 추적
- 단위(unit): 파란색(0x13366d) 제목 줄(제N조 ..., 별첨의 법 조문명, 장해 분류 제목)로 구분
- 용어설명 박스(본문보다 작은 글씨)는 본문 흐름에서 빼서 별도 청크로 저장
- 긴 단위는 항(①..)/번호 목록 경계로 다시 분할
- 1~31쪽 안내자료는 페이지 단위
"""
import json
import re
from collections import Counter

import pymupdf

PDF = "policy.pdf"
import sys as _sys
_arg = lambda k, d: next((a.split("=", 1)[1] for a in _sys.argv[1:] if a.startswith(f"--{k}=")), d)
OUT = _arg("out", "chunks.json")      # 예: python parse.py --win=400 --out=chunks_w400.json
WIN = int(_arg("win", "500"))         # 윈도우 최대 글자 수 (대회 반영 한도 500)
BODY_START = 32          # 주계약 약관 본문 시작 쪽
MAX_CHARS = 900
WIN_CHARS = 700
HEAD_COLOR = 0x13366d
TABLE_HEAD_COLOR = 0x4c4c4c  # 부표/별첨 표 제목
FOOTER_Y = 785

MAIN = "주계약(ThePride신한우리아이치아보험PlusⅢ)"
SECTION_PATTERNS = [
    ("ThePride신한우리아이치아보험PlusⅢ", MAIN),
    ("보철치료보장특약A10", "보철치료보장특약A10"),
    ("크라운치료보장특약A10", "크라운치료보장특약A10"),
    ("특정임플란트치조골이식술치료보장특약A10", "특정임플란트치조골이식술치료보장특약A10"),
    ("보험금 대리청구 지정서비스특약Ⅱ", "보험금 대리청구 지정서비스특약Ⅱ"),
    ("신한단체취급보험료할인특약Ⅱ", "신한단체취급보험료할인특약Ⅱ"),
    ("장애인전용보험전환특약", "장애인전용보험전환특약"),
    ("특정신체부위·질병보장제한부 인수특약", "특정신체부위·질병보장제한부 인수특약"),
    ("표준하체인수특약", "표준하체인수특약"),
    ("[별첨1]", "[별첨1] 법 관련 인용 조문"),
    ("재해분류표", "[별첨2] 재해분류표"),
    ("장해분류표", "[별첨2] 장해분류표"),
    ("치아관련 질병 분류표", "[별첨2] 치아관련 질병 분류표"),
]
GUIDE = "안내자료(주계약 약관 앞부분)"

KEEP_NL_RE = re.compile(
    r"^(제\s?\d+[조관]|[①-⑳]|\d+\.\s|\d+\)|\(\d+\)|[가-하]\.\s|[가-하]\)|[-※◦•▶■□○●·]|<|\[|STEP)")


def section_of(texts):
    for t in texts:
        for key, name in SECTION_PATTERNS:
            if key in t:
                return name
    return None


def is_title_line(s):
    s = s.strip()
    return len(s) < 45 and any(s.startswith(k) for k, _ in SECTION_PATTERNS)


def extract_lines(page):
    """[{text, size, color, x, y}] - 줄 단위, 스트림 순서."""
    out = []
    for b in page.get_text("dict")["blocks"]:
        if b["type"] != 0:
            continue
        for l in b["lines"]:
            text = "".join(s["text"] for s in l["spans"]).replace("\t", " ")
            text = re.sub(r"[\x00-\x08\x0b-\x1f]", "", text)  # PDF 제어문자 제거
            if not text.strip():
                continue
            big = max(l["spans"], key=lambda s: len(s["text"].strip()))
            out.append({"text": text, "size": big["size"], "color": big["color"],
                        "x": l["bbox"][0], "y": l["bbox"][1]})
    return out


def body_size(lines):
    c = Counter()
    for l in lines:
        c[round(l["size"], 1)] += len(l["text"])
    return c.most_common(1)[0][0] if c else 0


def is_toc(lines):
    texts = [l["text"].strip() for l in lines]
    if any("목 차" in t for t in texts[:4]):
        return True
    art = sum(1 for t in texts if re.match(r"^제\s?\d+[조관]", t) and len(t) < 45)
    return len(texts) > 8 and art / len(texts) > 0.6


def join_lines(lines):
    out, prev = "", ""
    for l in lines:
        is_head = l.startswith("\x00")
        l = l.lstrip("\x00")
        s = l.strip()
        if not out:
            out = s
        elif is_head or prev.startswith("\x00"):
            out += "\n" + s
        elif KEEP_NL_RE.match(s) and not prev.rstrip().endswith("니"):
            out += "\n" + s
        elif prev.endswith(" ") or l.startswith(" "):
            out += " " + s
        else:
            out += s  # 한국어 단어 중간 줄바꿈
        prev = ("\x00" + l) if is_head else l
    return re.sub(r"[ \t]+", " ", out).strip()


def split_long(text):
    if len(text) <= MAX_CHARS:
        return [text]
    parts = re.split(r"\n(?=[①-⑳]|\d+\.\s|[가-하]\.\s)", text)
    chunks, cur = [], ""
    for p in parts:
        if cur and len(cur) + len(p) > MAX_CHARS:
            chunks.append(cur)
            cur = p
        else:
            cur = (cur + "\n" + p) if cur else p
    if cur:
        chunks.append(cur)
    final = []
    for c in chunks:
        if len(c) <= MAX_CHARS * 1.5:
            final.append(c)
            continue
        step = WIN_CHARS - 150
        for i in range(0, len(c), step):
            final.append(c[i:i + WIN_CHARS])
            if i + WIN_CHARS >= len(c):
                break
    return final


PASSAGE_MAX = 500   # 대회 채점은 passage 앞 500자만 반영
BOUNDARY_RE = re.compile(r"\n|(?<=[.。])\s|(?<=다\.)")


def make_windows(text, win=PASSAGE_MAX):
    """단위 텍스트를 최대 win자 윈도우로 자른다.
    문장/줄 경계마다 새 윈도우를 시작(겹침 허용)해서, 어떤 정답 문장도 한 윈도우 안에 통째로 들어가게 한다.
    반환: [(start, text)]"""
    text = text.strip()
    if len(text) <= win:
        return [(0, text)]
    nat = {0} | {m.end() for m in BOUNDARY_RE.finditer(text)}
    # 경계가 드문 구간(표 등)에서 틈이 생기지 않도록 200자마다 강제 시작점 추가
    forced = {k for k in range(0, len(text), 200) if not any(abs(k - b) < 60 for b in nat)}
    bounds = sorted(nat | forced)
    out, prev_end = [], -1
    for b in bounds:
        while b < len(text) and text[b].isspace():
            b += 1
        if b >= len(text):
            break
        hard_end = min(b + win, len(text))
        # 끝은 가능한 한 문장 경계에서 자름 (너무 짧아지면 그냥 win자에서 자름)
        cands = [e for e in bounds if b < e <= hard_end]
        end = cands[-1] if cands and (cands[-1] - b) >= win * 0.6 else hard_end
        if hard_end == len(text):
            end = len(text)
        if end <= prev_end:
            continue  # 이전 윈도우에 포함됨
        out.append((b, text[b:end].strip()))
        prev_end = end
        if end == len(text):
            break
    return out


def main():
    doc = pymupdf.open(PDF)
    raw = [extract_lines(p) for p in doc]

    # 1) 페이지별 섹션 결정
    sections = []
    cur = GUIDE
    for i, lines in enumerate(raw):
        foot = [l["text"] for l in lines if l["y"] >= FOOTER_Y]
        sec = section_of(foot)
        if sec is None and i + 1 < len(raw):
            body = [l for l in lines if l["y"] < FOOTER_Y]
            nsec = section_of([l["text"] for l in raw[i + 1] if l["y"] >= FOOTER_Y])
            if nsec and nsec != cur and (not body or is_toc(body)):
                sec = nsec  # 특약 표지/목차 쪽
        if sec:
            cur = sec
        sections.append(GUIDE if i + 1 < BODY_START else cur)

    # 2) 단위 나누기
    units = []
    asides = []  # 용어설명 박스

    def new_unit(sec, title, pno):
        units.append({"section": sec, "title": title, "lines": [], "pages": {pno}})

    # 본문 글씨 크기는 '섹션 전체'에서 가장 흔한 크기로 정한다.
    # (쪽 단위로 정하면 용어설명 박스가 많은 쪽에서 박스 크기가 본문으로 잘못 잡힘: 예) 55쪽)
    sec_lines = {}
    for i, lines in enumerate(raw):
        sec_lines.setdefault(sections[i], []).extend(l for l in lines if l["y"] < FOOTER_Y)
    sec_bs = {s: body_size(ls) for s, ls in sec_lines.items()}

    for i, lines in enumerate(raw):
        pno, sec = i + 1, sections[i]
        lines = [l for l in lines if l["y"] < FOOTER_Y]
        if not lines:
            continue
        if sec == GUIDE:
            new_unit(sec, f"{pno}쪽", pno)
            units[-1]["lines"] = [l["text"] for l in lines]
            continue
        if is_toc(lines):
            continue
        if sec.startswith("[별첨1]"):
            # 법 조문 쪽은 스트림 순서가 뒤섞여 있어 좌표(위->아래) 순서로 정렬. 표가 있는 다른 쪽은 스트림 순서 유지
            lines = sorted(lines, key=lambda l: (round(l["y"] / 3), l["x"]))
        bs = sec_bs[sec]
        aside_buf = []
        for l in lines:
            s = l["text"].strip()
            if is_title_line(s) and l["y"] < 120:
                continue  # 상단 특약명 반복
            if l["color"] == HEAD_COLOR and l["size"] >= 12.5 and not s.startswith("<"):
                if re.match(r"^제\s?\d+관", s):
                    continue  # 관 제목은 버림
                new_unit(sec, s, pno)
                units[-1]["lines"].append("\x00" + l["text"])
                continue
            if l["color"] == TABLE_HEAD_COLOR and l["size"] >= 16:
                # 부표 제목 ("부표1｜" + "보험금 지급기준표"): 연속된 제목 줄은 하나로 합침
                u = units[-1] if units else None
                # 제목 앞부분("부표1｜")만 있는 단위에 이어지는 제목 줄("보험금 지급기준표")만 합침
                if u and u.get("is_table_head") and len(u["lines"]) == 1 and u["title"].rstrip().endswith("｜"):
                    u["title"] += s
                    u["lines"][-1] += s
                else:
                    new_unit(sec, s, pno)
                    units[-1]["is_table_head"] = True
                    units[-1]["lines"].append("\x00" + s)
                continue
            in_table = bool(units) and units[-1].get("is_table_head") and units[-1]["section"] == sec
            if l["size"] < bs - 1.5 and l["size"] > 10 and not in_table:  # 부표(표) 안의 작은 글씨는 박스가 아님
                aside_buf.append(l["text"])
                continue
            if not units or units[-1]["section"] != sec:
                new_unit(sec, "", pno)
            units[-1]["lines"].append(l["text"])
            units[-1]["pages"].add(pno)
        if aside_buf:
            asides.append({"section": sec, "title": (units[-1]["title"] if units else "") + " [용어설명]",
                           "lines": aside_buf, "pages": {pno}})

    # 3) 청크 생성
    chunks, unit_texts = [], []
    for ui, u in enumerate(units + asides):
        text = join_lines(u["lines"])
        if len(text) < 15:
            continue
        unit_texts.append({"unit": ui, "section": u["section"], "title": u["title"], "text": text})
        for start, piece in make_windows(text, WIN):
            chunks.append({
                "id": f"c{len(chunks):05d}",
                "unit": ui,          # 같은 조(단위)에서 나온 윈도우끼리 묶기 위한 번호
                "start": start,      # 단위 텍스트 안에서의 시작 위치
                "section": u["section"],
                "title": u["title"],
                "pages": sorted(u["pages"]),
                "text": piece,
            })
    json.dump(chunks, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    # 조(단위) 원문: 평가 시 정답 문장 범위를 윈도우 크기와 무관하게 정하는 데 사용
    json.dump(unit_texts, open("units.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(len(chunks), "chunks (window", WIN, ")")
    for s, n in Counter(c["section"] for c in chunks).items():
        print(f"  {n:4d}  {s}")
    lens = sorted(len(c["text"]) for c in chunks)
    print("len p10/p50/p90/max:", lens[len(lens) // 10], lens[len(lens) // 2], lens[len(lens) * 9 // 10], lens[-1])


if __name__ == "__main__":
    main()

"""schedule.md 를 읽어 웹 UI 레이아웃(일정 화면) SVG 와 PNG 를 만든다.

사용법:
    python design/render_layout.py                      # 기본 일정 파일 사용
    python design/render_layout.py --schedule 경로.md     # 다른 일정 파일
    python design/render_layout.py --today 2026-12-10    # 기준 날짜 바꿔서 보기
    python design/render_layout.py --no-png              # SVG 만 만들기

일정 파일 형식은 schedule.md 의 "적는 방법"을 따른다.
"""
import argparse
import datetime as dt
import re
import subprocess
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SCHEDULE = Path(r"C:\Users\hi\Documents\my-schedule\schedule.md")
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
WEEKDAYS = "월화수목금토일"
DAYS_AHEAD = 7  # 오늘 포함 며칠 앞까지 보여줄지


# ---------------------------------------------------------------- 일정 읽기
def parse_schedule(text):
    """(한 번 일정 목록, 반복 일정 목록)을 돌려준다."""
    once, repeat = [], []
    section = None
    in_comment = False
    for raw in text.splitlines():
        line = raw.strip()
        if in_comment:
            in_comment = "-->" not in line
            continue
        if line.startswith("<!--"):
            in_comment = "-->" not in line
            continue
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if not line.startswith("- ") or section not in ("예정 일정", "반복 일정"):
            continue
        parts = [p.strip() for p in line[2:].split("|")]
        when, title = parts[0], parts[1] if len(parts) > 1 else ""
        memo = parts[2] if len(parts) > 2 else ""
        if not title:
            continue
        item = {"title": title, "memo": memo}
        if section == "예정 일정":
            m = re.match(r"(\d{4}-\d{2}-\d{2})(?:\s+(\d{1,2}:\d{2}(?:\s*~\s*\d{1,2}:\d{2})?))?$", when)
            if m:
                item["date"] = dt.date.fromisoformat(m.group(1))
                item["time"] = re.sub(r"\s+", "", m.group(2) or "")
                once.append(item)
        else:
            item["rule"] = when
            repeat.append(item)
    return once, repeat


def repeat_hits(rule, day):
    """반복 규칙이 그날에 해당하면 시간 문자열(없으면 ''), 아니면 None."""
    tm = re.search(r"(\d{1,2}:\d{2}(?:\s*~\s*\d{1,2}:\d{2})?)", rule)
    time = re.sub(r"\s+", "", tm.group(1)) if tm else ""
    if rule.startswith("매일"):
        return time
    m = re.match(r"매주\s+([월화수목금토일,\s]+)", rule)
    if m:
        days = re.findall(r"[월화수목금토일]", m.group(1))
        return time if WEEKDAYS[day.weekday()] in days else None
    m = re.match(r"매월\s+(\d{1,2})일", rule)
    if m:
        return time if day.day == int(m.group(1)) else None
    return None


def upcoming(once, repeat, today):
    """오늘부터 DAYS_AHEAD 일 안의 일정을 시간순으로 펼친다."""
    end = today + dt.timedelta(days=DAYS_AHEAD - 1)
    events = []
    for it in once:
        if today <= it["date"] <= end:
            events.append({**it, "kind": "once"})
    for it in repeat:
        for i in range(DAYS_AHEAD):
            day = today + dt.timedelta(days=i)
            time = repeat_hits(it["rule"], day)
            if time is not None:
                events.append({**it, "date": day, "time": time, "kind": "repeat"})
    events.sort(key=lambda e: (e["date"], e["time"] or "00:00"))
    return events


# ---------------------------------------------------------------- 그리기 도우미
def cut(s, n):
    return s if len(s) <= n else s[: n - 1] + "…"


def t(s):
    return escape(s, quote=True)


def badge(ev, today):
    """(글자, 배경색, 글자색)"""
    if ev["title"].startswith("[마감]"):
        return "마감", "#FFE8E0", "#C2410C"
    if ev["date"] == today:
        return "오늘", "#EAF1FF", "#1F4FBF"
    if ev["kind"] == "repeat":
        return "반복", "#E3F6EA", "#1E7A46"
    return "예정", "#EEF1F6", "#5A6478"


def when_label(ev):
    d = ev["date"]
    s = f"{d.month}/{d.day}({WEEKDAYS[d.weekday()]})"
    return f"{s} {ev['time']}" if ev["time"] else f"{s} 종일"


# ---------------------------------------------------------------- SVG 만들기
def build_svg(events, today):
    today_ev = [e for e in events if e["date"] == today]
    deadlines = [e for e in events if e["title"].startswith("[마감]")]
    d_label = f"{today.month}월 {today.day}일({WEEKDAYS[today.weekday()]})"

    # 업무 영역 표: 최대 5줄
    rows = []
    if not events:
        rows.append('<text x="640" y="470" font-size="15" fill="#A0A8B8" text-anchor="middle">'
                    "앞으로 7일 동안 등록된 일정이 없습니다</text>")
        rows.append('<text x="640" y="496" font-size="13" fill="#B4BBC9" text-anchor="middle">'
                    "schedule.md 에 일정을 적거나 Agent 에게 \"일정 추가해줘\"라고 말해 보세요</text>")
    for i, ev in enumerate(events[:5]):
        y = 384 + i * 48  # 글자 기준선
        label, bg, fg = badge(ev, today)
        rows.append(
            f'<text x="312" y="{y + 4}" font-size="13" fill="#3A4256">{t(when_label(ev))}</text>'
            f'<text x="452" y="{y + 4}" font-size="14" fill="#1F2A44">{t(cut(ev["title"], 16))}</text>'
            f'<text x="700" y="{y + 4}" font-size="13" fill="#8A94A8">{t(cut(ev["memo"], 11))}</text>'
            f'<rect x="880" y="{y - 10}" width="56" height="20" rx="10" fill="{bg}"/>'
            f'<text x="908" y="{y + 4}" font-size="12" font-weight="700" fill="{fg}" text-anchor="middle">{label}</text>'
            f'<line x1="296" y1="{y + 24}" x2="984" y2="{y + 24}" stroke="#EEF1F6"/>'
        )
    more = len(events) - 5
    if more > 0:
        rows.append(f'<text x="984" y="612" font-size="12" fill="#8A94A8" text-anchor="end">외 {more}건 더 있음</text>')

    # 아래 칸: 다가오는 마감
    dl = ['<text x="320" y="656" font-size="15" font-weight="700" fill="#1F2A44">다가오는 마감</text>']
    if not deadlines:
        dl.append('<text x="320" y="688" font-size="13" fill="#A0A8B8">7일 안에 마감이 없습니다</text>')
    for i, ev in enumerate(deadlines[:4]):
        y = 692 + i * 36
        dday = (ev["date"] - today).days
        dtxt = "D-day" if dday == 0 else f"D-{dday}"
        dl.append(
            f'<rect x="320" y="{y - 16}" width="56" height="22" rx="11" fill="#FFE8E0"/>'
            f'<text x="348" y="{y}" font-size="12" font-weight="700" fill="#C2410C" text-anchor="middle">{dtxt}</text>'
            f'<text x="392" y="{y}" font-size="14" fill="#1F2A44">{t(cut(ev["title"].replace("[마감]", "").strip(), 30))}</text>'
            f'<text x="960" y="{y}" font-size="13" fill="#8A94A8" text-anchor="end">{t(when_label(ev))}</text>'
        )

    # Agent 채팅 답변
    if today_ev:
        reply_head = f"오늘 일정은 {len(today_ev)}건입니다."
        reply_lines = [f"· {e['time'] or '종일'} {cut(e['title'], 16)}" for e in today_ev[:3]]
        if len(today_ev) > 3:
            reply_lines[-1] = f"· 외 {len(today_ev) - 2}건"
    else:
        reply_head = "오늘은 등록된 일정이 없습니다."
        reply_lines = [f"이번 주 일정 {len(events)}건, 마감 {len(deadlines)}건이에요."]
    bubble_h = 44 + 20 * len(reply_lines)
    reply = [f'<rect x="1060" y="292" width="320" height="{bubble_h}" rx="12" fill="#F1EDFF"/>',
             f'<text x="1076" y="318" font-size="13" font-weight="700" fill="#3A2C80">{t(reply_head)}</text>']
    for i, ln in enumerate(reply_lines):
        reply.append(f'<text x="1076" y="{342 + i * 20}" font-size="13" fill="#3A2C80">{t(ln)}</text>')

    menu = [("대시보드", 132), ("업무 목록", 180), ("문서 관리", 228), ("보고서", 276), ("일정", 324)]
    menu_svg = []
    for name, y in menu:
        if name == "일정":
            menu_svg.append(
                f'<rect x="12" y="{y - 12}" width="216" height="40" rx="8" fill="#EAF1FF"/>'
                f'<rect x="12" y="{y - 12}" width="4" height="40" rx="2" fill="#4C8DFF"/>'
                f'<rect x="32" y="{y}" width="16" height="16" rx="4" fill="#4C8DFF"/>'
                f'<text x="60" y="{y + 13}" font-size="15" font-weight="700" fill="#1F4FBF">{name}</text>')
        else:
            menu_svg.append(
                f'<rect x="32" y="{y}" width="16" height="16" rx="4" fill="#C3CAD8"/>'
                f'<text x="60" y="{y + 13}" font-size="15" fill="#3A4256">{name}</text>')

    def card(x, label, value, sub):
        return (f'<rect x="{x}" y="152" width="234" height="96" rx="12" fill="#FFFFFF" stroke="#E1E5EE"/>'
                f'<text x="{x + 20}" y="182" font-size="13" fill="#8A94A8">{label}</text>'
                f'<text x="{x + 20}" y="224" font-size="30" font-weight="700" fill="#1F2A44">{value}'
                f'<tspan font-size="14" font-weight="400" fill="#A0A8B8"> {sub}</tspan></text>')

    nl = "\n  "
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMin meet" font-family="'Malgun Gothic','Apple SD Gothic Neo',sans-serif">
  <!-- render_layout.py 로 만든 파일입니다. 직접 고치지 말고 스크립트를 다시 실행하세요. 기준일 {today.isoformat()} -->
  <rect width="1440" height="900" fill="#F4F6FA"/>

  <!-- ===== 상단 헤더 ===== -->
  <rect x="0" y="0" width="1440" height="64" fill="#1F2A44"/>
  <rect x="20" y="16" width="32" height="32" rx="8" fill="#4C8DFF"/>
  <text x="64" y="40" font-size="20" font-weight="700" fill="#FFFFFF">서비스 이름</text>
  <rect x="480" y="16" width="480" height="32" rx="16" fill="#2E3B5C"/>
  <text x="504" y="37" font-size="14" fill="#9AA7C2">🔍  검색어를 입력하세요</text>
  <text x="1290" y="37" font-size="13" fill="#C9D2E6" text-anchor="end">알림 · 설정 · 내 정보</text>
  <circle cx="1316" cy="32" r="12" fill="#2E3B5C"/>
  <circle cx="1356" cy="32" r="12" fill="#2E3B5C"/>
  <circle cx="1400" cy="32" r="16" fill="#4C8DFF"/>
  <text x="1400" y="37" font-size="13" font-weight="700" fill="#FFFFFF" text-anchor="middle">나</text>

  <!-- ===== 좌측 메뉴 ===== -->
  <rect x="0" y="64" width="240" height="836" fill="#FFFFFF"/>
  <line x1="240" y1="64" x2="240" y2="900" stroke="#E1E5EE"/>
  <text x="24" y="104" font-size="12" font-weight="700" fill="#8A94A8">메뉴</text>
  {nl.join(menu_svg)}
  <line x1="24" y1="368" x2="216" y2="368" stroke="#E1E5EE"/>
  <text x="24" y="396" font-size="12" font-weight="700" fill="#8A94A8">관리</text>
  <rect x="32" y="416" width="16" height="16" rx="4" fill="#C3CAD8"/><text x="60" y="429" font-size="15" fill="#3A4256">사용자</text>
  <rect x="32" y="464" width="16" height="16" rx="4" fill="#C3CAD8"/><text x="60" y="477" font-size="15" fill="#3A4256">설정</text>

  <!-- ===== 가운데 업무 영역: 일정 ===== -->
  <text x="272" y="108" font-size="22" font-weight="700" fill="#1F2A44">일정</text>
  <text x="272" y="132" font-size="13" fill="#8A94A8">홈 › 일정 · {t(d_label)} 기준</text>
  <rect x="904" y="92" width="104" height="36" rx="8" fill="#4C8DFF"/>
  <text x="956" y="115" font-size="14" font-weight="700" fill="#FFFFFF" text-anchor="middle">+ 새 일정</text>
  {card(272, "오늘", len(today_ev), "건")}
  {card(523, "앞으로 7일", len(events), "건")}
  {card(774, "7일 안 마감", len(deadlines), "건")}

  <rect x="272" y="268" width="736" height="600" rx="12" fill="#FFFFFF" stroke="#E1E5EE"/>
  <text x="296" y="302" font-size="16" font-weight="700" fill="#1F2A44">다가오는 일정</text>
  <rect x="296" y="320" width="688" height="40" fill="#F4F6FA"/>
  <text x="312" y="345" font-size="13" font-weight="700" fill="#5A6478">일시</text>
  <text x="452" y="345" font-size="13" font-weight="700" fill="#5A6478">내용</text>
  <text x="700" y="345" font-size="13" font-weight="700" fill="#5A6478">메모</text>
  <text x="880" y="345" font-size="13" font-weight="700" fill="#5A6478">구분</text>
  {nl.join(rows)}
  <rect x="296" y="624" width="688" height="220" rx="8" fill="#FAFBFD" stroke="#E1E5EE"/>
  {nl.join(dl)}

  <!-- ===== 우측 Agent 채팅 ===== -->
  <rect x="1040" y="64" width="400" height="836" fill="#FFFFFF"/>
  <line x1="1040" y1="64" x2="1040" y2="900" stroke="#E1E5EE"/>
  <line x1="1040" y1="120" x2="1440" y2="120" stroke="#E1E5EE"/>
  <circle cx="1072" cy="92" r="14" fill="#7B5CFF"/>
  <text x="1072" y="97" font-size="12" font-weight="700" fill="#FFFFFF" text-anchor="middle">AI</text>
  <text x="1096" y="90" font-size="15" font-weight="700" fill="#1F2A44">Agent 채팅</text>
  <circle cx="1100" cy="105" r="4" fill="#2BB673"/>
  <text x="1110" y="109" font-size="11" fill="#8A94A8">온라인</text>
  <text x="1416" y="97" font-size="18" fill="#8A94A8" text-anchor="end">⋯</text>
  <rect x="1060" y="144" width="290" height="64" rx="12" fill="#F1EDFF"/>
  <text x="1076" y="170" font-size="13" fill="#3A2C80">안녕하세요! 무엇을 도와드릴까요?</text>
  <text x="1076" y="192" font-size="13" fill="#3A2C80">일정을 물어보거나 추가해 보세요.</text>
  <rect x="1190" y="228" width="230" height="44" rx="12" fill="#4C8DFF"/>
  <text x="1206" y="255" font-size="13" fill="#FFFFFF">오늘 일정 알려줘</text>
  {nl.join(reply)}
  <rect x="1060" y="724" width="112" height="28" rx="14" fill="#FFFFFF" stroke="#D5DAE5"/><text x="1116" y="743" font-size="12" fill="#4C5670" text-anchor="middle">일정 추가</text>
  <rect x="1180" y="724" width="112" height="28" rx="14" fill="#FFFFFF" stroke="#D5DAE5"/><text x="1236" y="743" font-size="12" fill="#4C5670" text-anchor="middle">이번 주 요약</text>
  <rect x="1300" y="724" width="120" height="28" rx="14" fill="#FFFFFF" stroke="#D5DAE5"/><text x="1360" y="743" font-size="12" fill="#4C5670" text-anchor="middle">마감 확인</text>
  <line x1="1040" y1="772" x2="1440" y2="772" stroke="#E1E5EE"/>
  <rect x="1060" y="788" width="360" height="72" rx="12" fill="#F4F6FA" stroke="#D5DAE5"/>
  <text x="1076" y="816" font-size="13" fill="#A0A8B8">메시지를 입력하세요…</text>
  <circle cx="1394" cy="840" r="14" fill="#4C8DFF"/>
  <text x="1394" y="845" font-size="14" font-weight="700" fill="#FFFFFF" text-anchor="middle">↑</text>
</svg>
"""


def to_png(svg_path, png_path):
    profile = Path.home() / "AppData" / "Local" / "Temp" / "render_layout_edge"
    subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    f"--user-data-dir={profile}", "--window-size=1440,900",
                    f"--screenshot={png_path}", svg_path.resolve().as_uri()],
                   check=True, capture_output=True, timeout=90)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--schedule", type=Path, default=DEFAULT_SCHEDULE)
    ap.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    ap.add_argument("--out", type=Path, default=HERE / "web_ui_layout.svg")
    ap.add_argument("--no-png", action="store_true")
    a = ap.parse_args()

    once, repeat = parse_schedule(a.schedule.read_text(encoding="utf-8"))
    events = upcoming(once, repeat, a.today)
    a.out.write_text(build_svg(events, a.today), encoding="utf-8")
    print(f"SVG: {a.out}  (앞으로 7일 일정 {len(events)}건)")
    if not a.no_png:
        png = a.out.with_suffix(".png")
        to_png(a.out, png)
        print(f"PNG: {png}")


if __name__ == "__main__":
    main()

"""3단계: 요약 결과를 웹페이지(HTML)와 데이터(JSON)로 만듭니다.

만들어지는 파일 (docs 폴더 = GitHub Pages 웹사이트)
- docs/index.html              : 오늘의 브리핑 (사이트 첫 화면)
- docs/archive/2026-12-07.html : 날짜별 보관본
- docs/archive/index.html      : 지난 브리핑 목록
- docs/data/2026-12-07.json    : 나중에 앱/DB로 확장할 때 쓸 원본 데이터
- docs/market.html             : 주식시장 탭 (그리는 코드는 market_page.py)

파일 나눔: 디자인(CSS) = styles.py / 주식시장 탭 = market_page.py / 첫 화면·보관본 = 이 파일
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date, timedelta
from html import escape
from pathlib import Path

from . import market as mk
from . import tracking
from .hangul import outlet
from .models import Briefing, SummaryItem
from . import seo
from .ads import ad_card_html, ad_note_html
from .styles import CSS, DAYS_JS, FONTS, SPY  # noqa: F401  (now.py 등 예전 import 경로 유지)

def _links_html(item, limit: int = 4) -> str:
    links = [l for l in item.links if l["url"].startswith(("http://", "https://"))]
    shown = " ".join(
        f'<a href="{escape(l["url"], quote=True)}" target="_blank" rel="noopener">{escape(outlet(l["name"]))}</a>'
        for l in links[:limit])
    more = f' 외 {len(links) - limit}곳' if len(links) > limit else ""
    return shown + more


def _when(published: str) -> str:
    """'2026-12-09T06:30' → '12/09 06:30 보도' 칩. 시간 정보가 없는 옛날 데이터면 빈 칸."""
    if len(published or "") < 16:
        return ""
    return f'<span class="when">{published[5:7]}/{published[8:10]} {published[11:16]} 보도</span>'


def _item_html(item: SummaryItem) -> str:
    n = item.outlet_count
    count = f'<span class="count">{n}개 언론</span>' if n >= 2 else '<span class="count">단독 보도</span>'
    tag = f'<div class="tag">{escape(item.tag)}</div>' if item.tag else ""
    if item.ongoing_day >= 2:  # 대형 이슈 추적: 며칠째 이어지는 이슈
        tag = f'<span class="ongo">진행 중 · {item.ongoing_day}일차</span>' + tag
    chg = f'<p class="chg">전날 대비 변동: {escape(item.change)}</p>' if item.ongoing_day >= 2 and item.change else ""
    if item.points:
        body = "<ul>" + "".join(f"<li>{escape(p)}</li>" for p in item.points) + "</ul>"
    else:
        body = f'<p class="lead">{escape(item.summary)}</p>' if item.summary else ""
    inner = (f'<h3>{escape(item.headline)}</h3>{chg}{body}'
             f'<div class="src">{_when(item.published)}{count}<span>{_links_html(item)}</span></div>')
    if item.history and item.ongoing_day >= 2:
        return _days_html(item, tag, inner)
    return f'<article class="item">{tag}{inner}</article>'


def _days_html(item: SummaryItem, tag: str, today_inner: str) -> str:
    """대형 이슈 추적: 1일차 → 오늘까지 카드를 옆으로 넘겨 보기 (폰은 스와이프, 위 일차 버튼 눌러 이동).
    처음엔 맨 오른쪽(오늘)이 보이고, 오른쪽으로 밀면 지난 일차가 나옵니다."""
    tabs, slides = [], []
    prev_day = 0

    def gap(day: int) -> None:
        """그날 브리핑에 안 실린 일차는 자리만 표시 (예: 1일차 → 3일차 사이의 2일차)."""
        tabs.extend(f'<span class="dgap">{n}일차 안 실림</span>' for n in range(prev_day + 1, day))

    for h in item.history:
        gap(h["day"])
        prev_day = h["day"]
        md = f'{h["date"][5:7]}/{h["date"][8:10]}'
        tabs.append(f'<button type="button">{h["day"]}일차<small>{md}</small></button>')
        pts = "".join(f"<li>{escape(p)}</li>" for p in h.get("points") or [])
        chg = f'<p class="chg">전날 대비 변동: {escape(h["change"])}</p>' if h.get("change") else ""
        slides.append(f'<div class="dslide past"><div class="dlabel">{h["day"]}일차 · {md}</div>'
                      f'<h3>{escape(h["headline"])}</h3>{chg}{"<ul>" + pts + "</ul>" if pts else ""}</div>')
    gap(item.ongoing_day)
    # 기사 시각이 아니라 브리핑 날짜 (밤사이 기사는 전날 시각이라 앞 일차와 날짜가 겹쳤음)
    md = (date.fromisoformat(item.chain[:10]) + timedelta(days=item.ongoing_day - 1)).strftime("%m/%d")
    tabs.append(f'<button type="button" class="on">{item.ongoing_day}일차<small>{md}</small></button>')
    slides.append(f'<div class="dslide now"><div class="dlabel">{item.ongoing_day}일차 · 최신</div>{today_inner}</div>')
    return (f'<article class="item days">{tag}<span class="dhint">옆으로 밀면 1일차부터 ↔</span>'
            f'<div class="dtabs">{"".join(tabs)}</div><div class="dtrack">{"".join(slides)}</div></article>')


def _top3_html(items: list[SummaryItem]) -> str:
    if not items:
        return ""
    lis = "".join(f'<li><div><p>{escape(i.headline)}</p><div class="src">{_when(i.published)}<span>{_links_html(i, 3)}</span></div></div></li>'
                  for i in items)
    return (f'<section id="top" class="top card"><h2 class="sec">오늘의 핵심 <small>TOP 3</small></h2>'
            f'<ol>{lis}</ol></section>')


def _model_label(model: str) -> str:
    m = (model or "").lower()
    if not m:
        return ""
    if m.startswith("gemini"):
        return f"Gemini · {model}"
    if m.startswith("claude"):
        return "Claude" + ("" if m == "claude" else f" · {model}")
    return model


def _byline(briefing: Briefing) -> str:
    if not briefing.ai_used:
        return '<span class="chip">요약 없음 · 원문 제목 모음</span>'
    when = f'<span class="chip">{escape(briefing.summarized_at)} 정리</span>' if briefing.summarized_at else ""
    return f'<span class="chip">요약 {escape(_model_label(briefing.model))}</span>{when}'


def _market_meta(m) -> str:
    """증시 영향 한 줄 아래: 관련 종목 · 영향 기간 · 반대 변수(리스크)."""
    bits = []
    if m.tickers:
        bits.append(f"<span>관련 <b>{escape(m.tickers)}</b></span>")
    if m.horizon:
        bits.append(f'<span class="hz">{escape(m.horizon)}</span>')
    if m.sectors:
        bits.append(f"<span>{escape(m.sectors)}</span>")
    meta = f'<div class="mmeta">{"".join(bits)}</div>' if bits else ""
    risk = f'<div class="mrisk">반대 변수: {escape(m.risk)}</div>' if m.risk else ""
    return meta + risk


def _market_html(briefing: Briefing, more_href: str = "") -> str:
    if not (briefing.market_overview or briefing.market_items):
        return ""
    cls = {"상승 요인": "up", "하락 요인": "down"}
    short = {"상승 요인": "상승", "하락 요인": "하락", "혼재": "혼재"}
    n = {k: sum(1 for m in briefing.market_items if m.direction == k) for k in ("상승 요인", "하락 요인", "혼재")}
    stats = (f'<div class="mstats"><div class="u"><strong>{n["상승 요인"]}</strong><span>상승 요인</span></div>'
             f'<div class="d"><strong>{n["하락 요인"]}</strong><span>하락 요인</span></div>'
             f'<div><strong>{n["혼재"]}</strong><span>혼재</span></div></div>') if briefing.market_items else ""
    rows = "".join(
        f'<div class="mrow"><span class="pill {cls.get(m.direction, "")}">{escape(short.get(m.direction, m.direction))}</span>'
        f'<div><p>{escape(m.text)}</p>{_market_meta(m)}</div></div>'
        for m in briefing.market_items)
    flow = f'<p class="flow">📈 {escape(briefing.market_flow)}</p>' if briefing.market_flow else ""
    more = f'<a class="more" href="{more_href}">주식시장 탭에서 지수·업종 흐름 보기 →</a>' if more_href else ""
    return (f'<section id="market" class="market card"><h2 class="sec">증시 영향 <small>MARKET</small></h2>'
            f'{stats}<p class="ov">{escape(briefing.market_overview)}</p>{flow}{rows}{more}'
            '<p class="disclaimer">뉴스를 바탕으로 한 일반적인 시장 분석이며 투자 권유가 아닙니다. 투자 판단과 책임은 본인에게 있습니다.</p>'
            '</section>')


# [사용 안 함 · 주석 보관] 예전 사이트 맨 아래 'AI 사용 기록' 카드.
# 지금은 사이트에 안 띄우고 usage_report.py 로 채팅 보고만 합니다.
# 다시 켜려면: 아래 # 을 지우고, save_site() 안의 usage_html 두 줄 주석도 풀면 됩니다
#             (build_html 에 usage_html 인자 + {usage_html} 자리도 다시 넣어야 함).
# def _usage_html(briefing: Briefing, docs_dir: Path | None, date_key: str, limits: dict | None) -> str:
#     """사이트 맨 아래 'AI 사용 기록' 카드: 오늘 토큰, 이번 달 합계, Claude 한도."""
#     rows = []
#     t = briefing.tokens or {}
#     if briefing.ai_used and t:
#         approx = "약 " if t.get("estimated") else ""
#         note = " (추정)" if t.get("estimated") else ""
#         rows.append(("오늘", f"{escape(_model_label(briefing.model))} · 입력 {approx}{t.get('in', 0):,} / "
#                              f"출력 {approx}{t.get('out', 0):,} 토큰{note}"))
#     elif not briefing.ai_used:
#         rows.append(("오늘", "아직 AI 요약 전"))
#     if docs_dir is not None and date_key:
#         month = date_key[:7]
#         stat = {"gemini": [0, 0], "claude": [0, 0]}
#         claude_log = []  # Claude(구독)로 요약한 날마다 한 줄씩
#         for f in sorted((docs_dir / "data").glob(f"{month}-*.json")):
#             try:
#                 d = json.loads(f.read_text(encoding="utf-8"))
#             except (ValueError, OSError):
#                 continue
#             if not d.get("ai_used"):
#                 continue
#             k = "gemini" if str(d.get("model", "")).lower().startswith("gemini") else "claude"
#             tk = d.get("tokens") or {}
#             stat[k][0] += 1
#             stat[k][1] += int(tk.get("in", 0)) + int(tk.get("out", 0))
#             if k == "claude":
#                 claude_log.append((d.get("summarized_at") or f.stem,
#                                    _model_label(d.get("model")),
#                                    int(tk.get("in", 0)) + int(tk.get("out", 0))))
#         rows.append(("이번 달", f"Gemini {stat['gemini'][0]}회 · {stat['gemini'][1]:,} 토큰 / "
#                                f"Claude {stat['claude'][0]}회 · 약 {stat['claude'][1]:,} 토큰"))
#         if docs_dir is not None and date_key:
#             log = "".join(f"<li>{escape(w)} · {escape(m)} · 약 {n:,} 토큰</li>" for w, m, n in reversed(claude_log))
#             rows.append(("Claude 요약한 날", f"<ul class=ulog>{log}</ul>" if log else "이번 달 아직 없음"))
#     if limits:
#         per = int(limits.get("max_articles_per_section", 12))
#         cap = int(limits.get("max_prompt_chars", 30000))
#         rows.append(("Claude 한도", f"하루 최대 1번 (07:40, Gemini 실패한 날만) · 나라별 기사 {per}개 · "
#                                    f"입력 최대 {cap:,}자 (약 {round(cap / 1.3):,} 토큰)"))
#     if not rows:
#         return ""
#     body = "".join(f'<div class="urow"><span>{a}</span><span>{b}</span></div>' for a, b in rows)
#     return f'<section id="usage" class="usage card"><h2 class="sec">AI 사용 기록</h2>{body}</section>'


FOOTER = ("각 항목은 여러 언론의 공개된 기사 제목과 요약문을 바탕으로 정리했으며, 기사 원문을 싣지 않습니다. "
          "요약에는 오류가 있을 수 있으니 중요한 내용은 출처 링크의 원문을 확인해 주세요. "
          "'N개 언론'은 서로 다른 언론사 N곳이 같은 사건을 보도했다는 뜻입니다.")


def app_head(base: str) -> str:
    """폰 '홈 화면에 추가'용 태그. base 는 docs 폴더까지의 상대 경로 ("" 또는 "../")."""
    return (f'<link rel="manifest" href="{base}manifest.webmanifest">'
            f'<link rel="apple-touch-icon" href="{base}apple-touch-icon.png">'
            '<meta name="theme-color" content="#dfe8ff">'
            '<meta name="apple-mobile-web-app-capable" content="yes">'
            '<meta name="apple-mobile-web-app-title" content="팩트브리핑">'
            f'<script>if("serviceWorker" in navigator)navigator.serviceWorker.register("{base}sw.js");</script>')


def build_html(date_label: str, briefing: Briefing, notice: str = "", nav: str = "",
               app_base: str | None = None, market_href: str = "", path: str = "", day: str = "") -> str:
    tabs = ['<a href="#top">핵심</a>'] if briefing.top3 else []
    body = [_top3_html(briefing.top3)]
    for sec in briefing.sections:
        short = "경제인·기업" if sec["id"] == "people" else sec["name"]
        tabs.append(f'<a href="#s-{escape(sec["id"])}">{escape(short)}</a>')
        items = "".join(_item_html(it) for it in sec["items"]) or "<p class='notice'>최근 24시간 내 수집된 기사가 없습니다.</p>"
        body.append(f'<section id="s-{escape(sec["id"])}" class="card"><h2 class="sec">{escape(sec["name"])}'
                    f'<small>{len(sec["items"])}건</small></h2>{items}</section>')
    market = _market_html(briefing, market_href)
    if market:
        tabs.append('<a href="#market">증시 영향</a>')
    if market_href:  # 주식시장 탭 (별도 화면) - 잘 보이게 '핵심' 바로 다음 자리
        tabs.insert(1 if briefing.top3 else 0, f'<a href="{market_href}">📈 주식시장</a>')
    archive_btn = nav
    all_items = [it for sec in briefing.sections for it in sec["items"]]
    n_issues = len(all_items)
    n_outlets = len({l["name"] for it in all_items for l in it.links})
    n_secs = len(briefing.sections)
    notice_html = f'<p class="notice">{escape(notice)}</p>' if notice else ""
    title = f"글로벌 팩트 브리핑 · {date_label}"
    head_extra = ""
    if app_base is not None:  # 웹사이트용 (이메일에는 안 넣음)
        desc = seo.briefing_description([i.headline for i in briefing.top3])
        head_extra = seo.head_tags(title, path, desc, day) + FONTS + app_head(app_base)
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>{CSS}</style>{head_extra}</head>
<body><div class="wrap">
<header class="hero card">
<div class="topline"><span class="brand"><b>F</b>팩트브리핑</span>{archive_btn}</div>
<div class="date">{escape(date_label)}</div>
<h1>오늘 세계에서<br>일어난 일</h1>
<div class="stats"><div class="stat"><strong>{n_issues}</strong><span>정리한 이슈</span></div>
<div class="stat"><strong>{n_outlets}</strong><span>참고한 언론</span></div>
<div class="stat"><strong>{n_secs}</strong><span>국가·분야</span></div></div>
<div class="meta">{_byline(briefing)}</div>
</header>
<nav class="tabs">{''.join(tabs)}</nav>
{notice_html}
{''.join(body)}
{market}
{ad_card_html()}
<footer>{escape(FOOTER)}{ad_note_html()}</footer>
</div>{SPY}{DAYS_JS}</body></html>"""


def build_text(date_label: str, briefing: Briefing) -> str:
    """HTML을 못 보는 메일 프로그램용 글자 버전."""
    out = [f"글로벌 팩트 브리핑 · {date_label}", ""]
    if briefing.top3:
        out += ["⚡ 오늘 꼭 알아야 할 3가지"] + [f"{n}. {t.headline}" for n, t in enumerate(briefing.top3, 1)] + [""]
    for sec in briefing.sections:
        out += [f"■ {sec['name']}", ""]
        for it in sec["items"]:
            out.append(f"- {it.headline}")
            for p in it.points or ([it.summary] if it.summary else []):
                out.append(f"  · {p}")
            for l in it.links[:3]:
                out.append(f"  · {outlet(l['name'])}: {l['url']}")
            out.append("")
    if briefing.market_overview:
        out += ["📈 오늘 뉴스가 증시에 줄 영향", briefing.market_overview]
        out += [f"- [{m.direction}] {m.text} ({m.sectors})" for m in briefing.market_items]
        out += ["(AI 분석, 투자 권유 아님)", ""]
    return "\n".join(out)


def _plain(item: SummaryItem) -> dict:
    """JSON 저장용 (지난 일차 history 는 화면에만 쓰고 저장하지 않음 → 파일이 날마다 불어나지 않게)."""
    d = asdict(item)
    d.pop("history", None)
    return d


def save_site(docs_dir: Path, date_key: str, date_label: str, briefing: Briefing, notice: str = "",
              limits: dict | None = None) -> Path:
    archive = docs_dir / "archive"
    data = docs_dir / "data"
    archive.mkdir(parents=True, exist_ok=True)
    data.mkdir(parents=True, exist_ok=True)

    # 0) 대형 이슈 추적: 오늘 이슈 제목 기록 (AI 요약본일 때만, 같은 날 다시 돌면 덮어씀)
    try:
        tracking.save_today(data, date_key, briefing)
    except Exception as e:
        print(f"   (이슈 기록 건너뜀: {e})")
    try:  # 이어지는 이슈엔 지난 일차 카드를 붙여 옆으로 넘겨 보게 (AI 호출 없음)
        tracking.attach_history(data, date_key, briefing)
    except Exception as e:
        print(f"   (일차별 카드 붙이기 건너뜀: {e})")

    # 1) 데이터(JSON) 저장
    payload = {
        "date": date_key,
        "ai_used": briefing.ai_used,
        "model": briefing.model,
        "summarized_at": briefing.summarized_at,
        "tokens": briefing.tokens,
        "market_impact": {"overview": briefing.market_overview, "flow": briefing.market_flow,
                          "items": [asdict(m) for m in briefing.market_items]},
        "top3": [_plain(i) for i in briefing.top3],
        "sections": [{"id": s["id"], "name": s["name"], "items": [_plain(i) for i in s["items"]]}
                     for s in briefing.sections],
    }
    (data / f"{date_key}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2) 오늘 페이지 + 보관본
    # (AI 사용 기록은 사이트에 싣지 않고, 매일 07:40 작업 보고(채팅)에서 usage_report.py 로 알려 줍니다)
    # usage = _usage_html(briefing, docs_dir, date_key, limits)   ← 예전 카드 (주석 보관)
    (docs_dir / "index.html").write_text(
        build_html(date_label, briefing, notice, nav='<span style="display:flex;gap:6px;white-space:nowrap"><a class="pillbtn" href="now.html" style="padding:8px 13px">⚡ 지금 뉴스</a><a class="pillbtn" href="archive/" style="background:var(--chip);color:var(--ink);padding:8px 13px">지난 브리핑</a></span>', app_base="", market_href="market.html"),
        encoding="utf-8")
    # 속보 칸(하루에 여러 번 따로 갱신됨)도 첫 화면 맨 위에 다시 붙여 줍니다.
    try:
        from datetime import datetime, timezone
        from .breaking import load_state, patch_index
        patch_index(docs_dir / "index.html", load_state(data / "breaking.json"), datetime.now(timezone.utc))
    except Exception as e:  # 속보 칸 때문에 아침 브리핑이 실패하면 안 됨
        print(f"   (속보 칸 붙이기 건너뜀: {e})")
    (archive / f"{date_key}.html").write_text(
        build_html(date_label, briefing, notice, nav='<a class="pillbtn" href="../">오늘 브리핑</a>', app_base="../",
                   path=f"archive/{date_key}.html", day=date_key),
        encoding="utf-8")

    # 2.5) 주식시장 탭 (시세 숫자 + 오늘 AI 증시 분석)
    try:
        from .market_page import build_market_page
        (docs_dir / "market.html").write_text(
            build_market_page(date_label, briefing, mk.load(data / "market.json")), encoding="utf-8")
    except Exception as e:  # 주식 탭 때문에 아침 브리핑이 실패하면 안 됨
        print(f"   (주식시장 탭 만들기 건너뜀: {e})")

    # 3) 보관 목록 페이지
    days = sorted((p.stem for p in archive.glob("????-??-??.html")), reverse=True)
    links = "".join(f'<li><a href="{d}.html">{d}</a></li>' for d in days)
    (archive / "index.html").write_text(
        f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>지난 브리핑</title>{seo.head_tags("지난 브리핑 · 글로벌 팩트 브리핑", "archive/")}<style>{CSS}</style>{FONTS}{app_head("../")}</head><body><div class="wrap">'
        f'<header class="hero card"><div class="topline"><span class="brand"><b>F</b>팩트브리핑</span>'
        f'<a class="pillbtn" href="../">오늘 브리핑</a></div><h1>지난 브리핑</h1></header>'
        f'<div class="archive card"><ul>{links}</ul></div></div></body></html>',
        encoding="utf-8")

    # 4) 검색엔진용 robots.txt · sitemap.xml
    seo.write_site_files(docs_dir)
    return docs_dir / "index.html"

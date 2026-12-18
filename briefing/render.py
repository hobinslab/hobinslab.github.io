"""3단계: 요약 결과를 웹페이지(HTML)와 데이터(JSON)로 만듭니다.

만들어지는 파일 (docs 폴더 = GitHub Pages 웹사이트)
- docs/index.html              : 오늘의 브리핑 (사이트 첫 화면)
- docs/archive/2026-12-07.html : 날짜별 보관본
- docs/archive/index.html      : 지난 브리핑 목록
- docs/data/2026-12-07.json    : 나중에 앱/DB로 확장할 때 쓸 원본 데이터
"""

from __future__ import annotations

import json
from dataclasses import asdict
from html import escape
from pathlib import Path

from . import market as mk
from . import tracking
from .summarize import Briefing, SummaryItem

CSS = """
html{color-scheme:light}
:root{--ink:#111214;--sub:#4b4f58;--muted:#8b909a;--line:rgba(17,18,20,.07);--card:rgba(255,255,255,.62);
      --card-solid:#fff;--chip:rgba(255,255,255,.7);--up:#0e8a55;--upbg:#dcf3e6;--down:#d1352b;--downbg:#fde3e0;
      --mixbg:#eef0f4;--bg1:#cfe0ff;--bg2:#fff1b8;--bg3:#e6ecff;--shadow:0 10px 30px rgba(40,60,110,.08)}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;min-height:100vh;color:var(--ink);background:var(--bg3);
     font-family:"Pretendard Variable",Pretendard,-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;
     line-height:1.65;letter-spacing:-0.015em;word-break:keep-all;position:relative;overflow-x:hidden}
body:before,body:after{content:"";position:fixed;z-index:-1;border-radius:50%;filter:blur(80px);opacity:.9;pointer-events:none}
body:before{width:70vmax;height:70vmax;left:-25vmax;top:-30vmax;background:var(--bg1)}
body:after{width:60vmax;height:60vmax;right:-25vmax;top:10vmax;background:var(--bg2)}
a{color:inherit}
.wrap{max-width:680px;margin:0 auto;padding:20px 16px 64px}
.card{background:var(--card);backdrop-filter:blur(24px) saturate(140%);-webkit-backdrop-filter:blur(24px) saturate(140%);
      border:1px solid rgba(255,255,255,.55);border-radius:26px;box-shadow:var(--shadow);padding:22px 20px;margin:0 0 14px}
header.hero{padding:26px 22px 22px}
.topline{display:flex;justify-content:space-between;align-items:center;margin-bottom:22px}
.brand{font-weight:800;font-size:15px;letter-spacing:-0.02em}
.brand b{display:inline-grid;place-items:center;width:28px;height:28px;border-radius:10px;background:var(--ink);color:var(--card-solid);
      font-size:13px;margin-right:8px;vertical-align:middle}
.pillbtn{display:inline-block;background:var(--ink);color:var(--card-solid);text-decoration:none;font-size:13px;font-weight:600;
      padding:8px 16px;border-radius:999px}
.date{font-size:14px;color:var(--sub);font-weight:600}
h1{font-size:34px;font-weight:800;line-height:1.2;margin:4px 0 14px;letter-spacing:-0.04em}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:18px 0 14px}
.stat{background:var(--chip);border-radius:18px;padding:12px 14px}
.stat strong{display:block;font-size:26px;font-weight:800;letter-spacing:-0.04em;line-height:1.1}
.stat span{font-size:12px;color:var(--muted);font-weight:600}
.meta{display:flex;flex-wrap:wrap;gap:6px}
.chip{display:inline-block;font-size:12px;font-weight:600;color:var(--sub);background:var(--chip);padding:5px 11px;border-radius:999px}
nav.tabs{position:sticky;top:10px;z-index:5;display:flex;gap:6px;overflow-x:auto;padding:6px;margin:0 0 14px;scrollbar-width:none;
      background:var(--card);backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);border-radius:999px;box-shadow:var(--shadow)}
nav.tabs::-webkit-scrollbar{display:none}
nav.tabs a{flex:none;text-decoration:none;font-size:14px;font-weight:600;color:var(--sub);padding:7px 14px;border-radius:999px;transition:.15s}
nav.tabs a.on,nav.tabs a:hover{background:var(--ink);color:var(--card-solid)}
.notice{font-size:14px;color:var(--sub);background:var(--chip);padding:12px 16px;border-radius:16px;margin:0 0 14px}
section{scroll-margin-top:72px}
h2.sec{display:flex;align-items:center;justify-content:space-between;font-size:20px;font-weight:800;margin:0 0 6px;letter-spacing:-0.03em}
h2.sec small{font-size:12px;font-weight:700;color:var(--muted);background:var(--chip);padding:3px 10px;border-radius:999px;letter-spacing:0}
.top ol{list-style:none;margin:6px 0 0;padding:0;counter-reset:t}
.top li{counter-increment:t;display:grid;grid-template-columns:40px 1fr;gap:0 10px;padding:14px 0;border-top:1px solid var(--line)}
.top li:first-child{border-top:none}
.top li:before{content:counter(t);display:grid;place-items:center;width:34px;height:34px;border-radius:12px;background:var(--ink);
      color:var(--card-solid);font-size:16px;font-weight:800}
.top p{margin:0 0 4px;font-size:16.5px;font-weight:700;line-height:1.5}
.item{padding:18px 0;border-top:1px solid var(--line)}
h2.sec+.item{border-top:none}
.tag{display:inline-block;font-size:11.5px;font-weight:700;color:var(--sub);background:var(--chip);padding:3px 9px;border-radius:999px;margin-bottom:8px}
.item h3{font-size:17.5px;font-weight:800;line-height:1.45;margin:0 0 8px;letter-spacing:-0.03em}
.item ul{list-style:none;margin:0 0 10px;padding:0}
.item li{position:relative;padding-left:14px;margin:0 0 5px;color:var(--sub);font-size:15px}
.item li:before{content:"";position:absolute;left:2px;top:.72em;width:5px;height:5px;border-radius:50%;background:var(--muted)}
.item p.lead{margin:0 0 10px;color:var(--sub);font-size:15px}
.src{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;font-size:12.5px;color:var(--muted)}
.src a{text-decoration:none;border-bottom:1px solid var(--line)}
.src a:hover{color:var(--ink);border-color:var(--ink)}
.when{font-weight:600;color:var(--sub)}
.count{font-weight:700;color:var(--ink);background:var(--chip);padding:2px 9px;border-radius:999px}
.mstats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0}
.mstats div{border-radius:18px;padding:12px 14px;background:var(--mixbg)}
.mstats .u{background:var(--upbg)} .mstats .d{background:var(--downbg)}
.mstats strong{display:block;font-size:26px;font-weight:800;line-height:1.1;letter-spacing:-0.04em}
.mstats .u strong{color:var(--up)} .mstats .d strong{color:var(--down)}
.mstats span{font-size:12px;font-weight:600;color:var(--sub)}
.market .ov{font-size:16px;font-weight:600;line-height:1.65;margin:4px 0 6px}
.mrow{display:grid;grid-template-columns:56px 1fr;gap:12px;padding:14px 0;border-top:1px solid var(--line)}
.pill{align-self:start;text-align:center;font-size:12px;font-weight:700;padding:4px 0;border-radius:999px;background:var(--mixbg);color:var(--sub)}
.pill.up{background:var(--upbg);color:var(--up)} .pill.down{background:var(--downbg);color:var(--down)}
.mrow p{margin:0 0 4px;font-size:15px}
.mrow .sectors{font-size:12.5px;color:var(--muted)}
.disclaimer{font-size:12px;color:var(--muted);margin:12px 0 0}
.ongo{display:inline-block;font-size:11.5px;font-weight:800;color:#b4570b;background:#fff0d9;padding:3px 9px;border-radius:999px;margin:0 6px 8px 0}
.chg{margin:0 0 10px;font-size:13.5px;font-weight:600;color:#8a4a0f;background:rgba(255,240,217,.6);padding:7px 11px;border-radius:12px}
.mmeta{display:flex;flex-wrap:wrap;gap:4px 8px;font-size:12.5px;color:var(--sub);margin-top:4px}
.mmeta b{font-weight:700;color:var(--ink)}.mmeta .hz{font-weight:700;background:var(--chip);padding:1px 8px;border-radius:999px}
.mrisk{font-size:12.5px;color:var(--muted);margin-top:3px}
.flow{font-size:15px;font-weight:600;background:var(--chip);border-radius:16px;padding:12px 14px;margin:8px 0}
.more{display:inline-block;margin-top:12px;font-size:13px;font-weight:700;text-decoration:none;background:var(--ink);color:var(--card-solid);padding:7px 14px;border-radius:999px}
.qrow{display:grid;grid-template-columns:1fr auto 64px;gap:10px;align-items:center;padding:11px 0;border-top:1px solid var(--line)}
h2.sec+.qrow{border-top:none}
.qrow .nm{font-weight:700;font-size:15px}.qrow .sub{display:block;font-size:11.5px;color:var(--muted);font-weight:600}
.qrow .px{text-align:right;font-weight:800;font-size:15px;letter-spacing:-0.02em}
.qrow .px small{display:block;font-size:12px;font-weight:700}
.qrow .up{color:var(--up)}.qrow .down{color:var(--down)}.qrow .flat{color:var(--muted)}
.picks{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px}
.picks>div{border-radius:18px;padding:12px 14px;background:var(--upbg)}.picks>div.d{background:var(--downbg)}
.picks h3{margin:0 0 6px;font-size:14px;font-weight:800}.picks>div h3{color:var(--up)}.picks>div.d h3{color:var(--down)}
.picks ul{list-style:none;margin:0;padding:0}.picks li{font-size:13.5px;font-weight:700;padding:3px 0}
.picks li span{display:block;font-size:11.5px;font-weight:600;color:var(--sub)}
.usage{font-size:13px}
.usage h2.sec{font-size:16px}
.urow{display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-top:1px solid var(--line)}
.urow span:first-child{color:var(--muted);font-weight:600;flex:none}
.urow span:last-child{text-align:right;color:var(--sub)}
.ulog{list-style:none;margin:0;padding:0}.ulog li{padding:2px 0}
footer{padding:8px 8px 0;font-size:12px;color:var(--muted);line-height:1.7}
.archive ul{padding:0;margin:0}
.archive li{list-style:none;border-top:1px solid var(--line)}
.archive li:first-child{border-top:none}
.archive a{display:block;padding:14px 0;text-decoration:none;font-size:16px;font-weight:700}
@media (max-width:520px){h1{font-size:29px}.stat strong,.mstats strong{font-size:22px}.card{border-radius:22px;padding:20px 18px}}
"""

FONTS = '<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">'

SPY = """<script>(function(){var t=[].slice.call(document.querySelectorAll('nav.tabs a[href^="#"]'));if(!t.length)return;
function f(){var y=window.scrollY+90,c=t[0];t.forEach(function(a){var s=document.querySelector(a.getAttribute('href'));if(s&&s.offsetTop<=y)c=a});
t.forEach(function(a){a.classList.toggle('on',a===c)});}window.addEventListener('scroll',f,{passive:true});f();})();</script>"""


def _links_html(item, limit: int = 4) -> str:
    links = [l for l in item.links if l["url"].startswith(("http://", "https://"))]
    shown = " ".join(
        f'<a href="{escape(l["url"], quote=True)}" target="_blank" rel="noopener">{escape(l["name"])}</a>'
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
    return (f'<article class="item">{tag}<h3>{escape(item.headline)}</h3>{chg}{body}'
            f'<div class="src">{_when(item.published)}{count}<span>{_links_html(item)}</span></div></article>')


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
               app_base: str | None = None, market_href: str = "") -> str:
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
    head_extra = (FONTS + app_head(app_base)) if app_base is not None else ""
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>글로벌 팩트 브리핑 · {escape(date_label)}</title>
<meta name="description" content="세계 주요 뉴스와 경제인 동향, 증시 영향을 매일 아침 정리합니다.">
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
<footer>{escape(FOOTER)}</footer>
</div>{SPY}</body></html>"""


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
                out.append(f"  · {l['name']}: {l['url']}")
            out.append("")
    if briefing.market_overview:
        out += ["📈 오늘 뉴스가 증시에 줄 영향", briefing.market_overview]
        out += [f"- [{m.direction}] {m.text} ({m.sectors})" for m in briefing.market_items]
        out += ["(AI 분석, 투자 권유 아님)", ""]
    return "\n".join(out)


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

    # 1) 데이터(JSON) 저장
    payload = {
        "date": date_key,
        "ai_used": briefing.ai_used,
        "model": briefing.model,
        "summarized_at": briefing.summarized_at,
        "tokens": briefing.tokens,
        "market_impact": {"overview": briefing.market_overview, "flow": briefing.market_flow,
                          "items": [asdict(m) for m in briefing.market_items]},
        "top3": [asdict(i) for i in briefing.top3],
        "sections": [{"id": s["id"], "name": s["name"], "items": [asdict(i) for i in s["items"]]}
                     for s in briefing.sections],
    }
    (data / f"{date_key}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2) 오늘 페이지 + 보관본
    # (AI 사용 기록은 사이트에 싣지 않고, 매일 07:40 작업 보고(채팅)에서 usage_report.py 로 알려 줍니다)
    (docs_dir / "index.html").write_text(
        build_html(date_label, briefing, notice, nav='<span style="display:flex;gap:6px;white-space:nowrap"><a class="pillbtn" href="now.html" style="padding:8px 13px">⚡ 지금 뉴스</a><a class="pillbtn" href="archive/" style="background:var(--chip);color:var(--ink);padding:8px 13px">지난 브리핑</a></span>', app_base="", market_href="market.html"),
        encoding="utf-8")
    # 속보 칸(1시간마다 따로 갱신됨)도 첫 화면 맨 위에 다시 붙여 줍니다.
    try:
        from datetime import datetime, timezone
        from .breaking import load_state, patch_index
        patch_index(docs_dir / "index.html", load_state(data / "breaking.json"), datetime.now(timezone.utc))
    except Exception as e:  # 속보 칸 때문에 아침 브리핑이 실패하면 안 됨
        print(f"   (속보 칸 붙이기 건너뜀: {e})")
    (archive / f"{date_key}.html").write_text(
        build_html(date_label, briefing, notice, nav='<a class="pillbtn" href="../">오늘 브리핑</a>', app_base="../"),
        encoding="utf-8")

    # 2.5) 주식시장 탭 (시세 숫자 + 오늘 AI 증시 분석)
    try:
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
        f'<title>지난 브리핑</title><style>{CSS}</style>{FONTS}{app_head("../")}</head><body><div class="wrap">'
        f'<header class="hero card"><div class="topline"><span class="brand"><b>F</b>팩트브리핑</span>'
        f'<a class="pillbtn" href="../">오늘 브리핑</a></div><h1>지난 브리핑</h1></header>'
        f'<div class="archive card"><ul>{links}</ul></div></div></body></html>',
        encoding="utf-8")
    return docs_dir / "index.html"


# ---------------------------------------------------------------------------
# 주식시장 탭 (docs/market.html)
# ---------------------------------------------------------------------------

def _spark(vals: list[float], up: bool) -> str:
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1
    pts = " ".join(f"{i * 64 / (len(vals) - 1):.1f},{22 - (v - lo) / rng * 20 - 1:.1f}" for i, v in enumerate(vals))
    color = "var(--up)" if up else "var(--down)"
    return (f'<svg width="64" height="22" viewBox="0 0 64 22" aria-hidden="true">'
            f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="1.6" stroke-linejoin="round"/></svg>')


def _pct_html(v) -> str:
    if v is None:
        return '<small class="flat">-</small>'
    cls = "up" if v > 0.05 else "down" if v < -0.05 else "flat"
    arrow = "▲" if cls == "up" else "▼" if cls == "down" else ""
    return f'<small class="{cls}">{arrow}{abs(v):.2f}%</small>'


def _sg(v) -> str:
    return "-" if v is None else f"{v:+.1f}%"


def _quote_row(x: dict) -> str:
    p = x["price"]
    price = f"{p:,.2f}" if p < 1000 else f"{p:,.0f}"
    spark = x.get("spark") or []
    up = len(spark) < 2 or spark[-1] >= spark[0]
    return (f'<div class="qrow"><div><span class="nm">{escape(x["name"])}</span>'
            f'<span class="sub">1주 {_sg(x.get("d5"))} · 1달 {_sg(x.get("m1"))}</span></div>'
            f'<div class="px">{price}{_pct_html(x.get("d1"))}</div>{_spark(spark, up)}</div>')


def _picks_html(briefing: Briefing) -> str:
    """증시 영향 항목의 '관련 종목'을 방향별로 모아 보여 줍니다 (추가 AI 호출 없음)."""
    ups = [m for m in briefing.market_items if m.direction == "상승 요인" and m.tickers]
    downs = [m for m in briefing.market_items if m.direction == "하락 요인" and m.tickers]
    if not (ups or downs):
        return ""

    def lis(ms):
        return "".join(f'<li>{escape(m.tickers)}<span>{escape(m.horizon or "")}{" · " if m.horizon and m.risk else ""}'
                       f'{("리스크: " + escape(m.risk)) if m.risk else ""}</span></li>' for m in ms) or "<li><span>오늘은 없음</span></li>"
    return (f'<section class="card"><h2 class="sec">AI가 보는 오늘의 종목 <small>예측</small></h2>'
            f'<div class="picks"><div><h3>▲ 강세 예상</h3><ul>{lis(ups)}</ul></div>'
            f'<div class="d"><h3>▼ 약세 예상</h3><ul>{lis(downs)}</ul></div></div>'
            '<p class="disclaimer">오늘 뉴스를 바탕으로 AI가 고른 관심 종목일 뿐, 매수·매도 추천이 아닙니다. 투자 판단과 책임은 본인에게 있습니다.</p></section>')


def build_market_page(date_label: str, briefing: Briefing, snap: dict | None) -> str:
    cards = []
    if mk.has_data(snap):
        idx = next((g for g in snap["groups"] if g["id"] == "index"), None)
        if idx and idx["items"]:
            n_up = sum(1 for x in idx["items"] if (x.get("d1") or 0) > 0.05)
            n_dn = sum(1 for x in idx["items"] if (x.get("d1") or 0) < -0.05)
            n_fl = len(idx["items"]) - n_up - n_dn
            mood = "오르는 쪽" if n_up > n_dn else "내리는 쪽" if n_dn > n_up else "엇갈림"
            flow = f'<p class="flow">📈 {escape(briefing.market_flow)}</p>' if briefing.market_flow else ""
            cards.append(f'<section id="flow" class="market card"><h2 class="sec">시장 전체 흐름 <small>{mood}</small></h2>'
                         f'<div class="mstats"><div class="u"><strong>{n_up}</strong><span>오른 지수</span></div>'
                         f'<div class="d"><strong>{n_dn}</strong><span>내린 지수</span></div>'
                         f'<div><strong>{n_fl}</strong><span>보합</span></div></div>{flow}</section>')
        for g in snap["groups"]:
            if g["items"]:
                cards.append(f'<section id="g-{escape(g["id"])}" class="card"><h2 class="sec">{escape(g["name"])}'
                             f'<small>전일 대비</small></h2>{"".join(_quote_row(x) for x in g["items"])}</section>')
        at = snap.get("fetched_at", "")
        when = f"{at[5:7]}/{at[8:10]} {at[11:16]} 기준 시세" if len(at) >= 16 else ""
    else:
        cards.append('<p class="notice">오늘은 시세를 가져오지 못했어요. 내일 아침에 다시 시도합니다.</p>')
        when = ""
    picks = _picks_html(briefing)
    market = _market_html(briefing)
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>주식시장 · 글로벌 팩트 브리핑</title>
<style>{CSS}</style>{FONTS}{app_head("")}</head>
<body><div class="wrap">
<header class="hero card">
<div class="topline"><span class="brand"><b>F</b>팩트브리핑</span><a class="pillbtn" href="./">오늘 브리핑</a></div>
<div class="date">{escape(date_label)}</div>
<h1>주식시장<br>한눈에</h1>
<div class="meta">{f'<span class="chip">{escape(when)}</span>' if when else ""}{_byline(briefing)}</div>
</header>
{''.join(cards)}
{picks}
{market}
<footer>시세는 전 거래일 종가 기준이며 늦게 반영될 수 있습니다. 모든 분석은 뉴스를 바탕으로 한 AI의 일반적인 의견이며 투자 권유가 아닙니다.</footer>
</div></body></html>"""

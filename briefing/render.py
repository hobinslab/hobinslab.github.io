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

from .summarize import Briefing, SummaryItem

CSS = """
:root{--paper:#faf9f6;--ink:#15171c;--sub:#4a4f5a;--muted:#8a8f99;--rule:#e4e2dc;--accent:#1f3c88;
      --up:#0b7a4b;--upbg:#e6f4ec;--down:#b42318;--downbg:#fdecea;--mixbg:#efeee9;--card:#ffffff}
@media (prefers-color-scheme:dark){:root{--paper:#121316;--ink:#ececee;--sub:#b5b8bf;--muted:#7d828c;--rule:#2a2c31;
      --accent:#8fb0ff;--up:#5cd69a;--upbg:#14281e;--down:#ff8a7a;--downbg:#2c1715;--mixbg:#24252a;--card:#1a1b1f}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);
     font-family:"Pretendard Variable",Pretendard,-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;
     line-height:1.7;letter-spacing:-0.01em;word-break:keep-all}
a{color:inherit}
.wrap{max-width:720px;margin:0 auto;padding:0 20px 64px}
.serif{font-family:"Noto Serif KR","Nanum Myeongjo",serif}
header.mast{padding:36px 0 18px;border-bottom:3px double var(--ink)}
.kicker{font-size:11px;letter-spacing:.22em;color:var(--muted);font-weight:600;text-transform:uppercase}
h1{font-family:"Noto Serif KR",serif;font-weight:900;font-size:40px;line-height:1.15;margin:6px 0 10px;letter-spacing:-0.03em}
.meta{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:13px;color:var(--sub)}
.meta span+span:before{content:"";display:inline-block;width:3px;height:3px;border-radius:50%;background:var(--muted);
     margin:0 10px 3px 0;vertical-align:middle}
nav.tabs{position:sticky;top:0;z-index:5;background:var(--paper);border-bottom:1px solid var(--rule);
     display:flex;gap:4px;overflow-x:auto;padding:10px 0;margin:0 0 8px;scrollbar-width:none}
nav.tabs::-webkit-scrollbar{display:none}
nav.tabs a{flex:none;text-decoration:none;font-size:14px;color:var(--sub);padding:5px 12px;border-radius:999px}
nav.tabs a:hover{background:var(--mixbg);color:var(--ink)}
.notice{font-size:14px;color:var(--sub);background:var(--mixbg);padding:12px 14px;border-radius:8px;margin:16px 0}
section{scroll-margin-top:56px}
h2.sec{display:flex;align-items:baseline;justify-content:space-between;font-family:"Noto Serif KR",serif;
     font-size:24px;font-weight:800;margin:44px 0 6px;padding-bottom:10px;border-bottom:1px solid var(--ink)}
h2.sec small{font-family:inherit;font-size:12px;font-weight:500;color:var(--muted);letter-spacing:.08em}
.top{margin:28px 0 8px}
.top ol{list-style:none;margin:0;padding:0;counter-reset:t}
.top li{counter-increment:t;display:grid;grid-template-columns:44px 1fr;gap:0 8px;padding:16px 0;border-bottom:1px solid var(--rule)}
.top li:before{content:"0" counter(t);font-family:"Noto Serif KR",serif;font-size:26px;font-weight:900;color:var(--accent);line-height:1.2}
.top p{margin:0;font-size:17px;font-weight:600;line-height:1.6}
.item{padding:22px 0;border-bottom:1px solid var(--rule)}
.item:last-child{border-bottom:none}
.tag{display:inline-block;font-size:12px;font-weight:700;color:var(--accent);margin-bottom:4px;letter-spacing:.02em}
.item h3{font-family:"Noto Serif KR",serif;font-size:20px;font-weight:800;line-height:1.45;margin:0 0 10px;letter-spacing:-0.02em}
.item ul{list-style:none;margin:0 0 12px;padding:0}
.item li{position:relative;padding-left:14px;margin:0 0 6px;color:var(--sub);font-size:15.5px}
.item li:before{content:"";position:absolute;left:0;top:.8em;width:5px;height:1px;background:var(--muted)}
.item p.lead{margin:0 0 12px;color:var(--sub);font-size:15.5px}
.src{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;font-size:12.5px;color:var(--muted)}
.src a{text-decoration:none;border-bottom:1px solid var(--rule)}
.src a:hover{color:var(--ink);border-color:var(--ink)}
.count{font-weight:600;color:var(--sub)}
.market{margin-top:8px}
.market .ov{font-size:17px;font-weight:600;line-height:1.65;margin:18px 0 6px}
.mrow{display:grid;grid-template-columns:72px 1fr;gap:12px;padding:16px 0;border-bottom:1px solid var(--rule)}
.pill{align-self:start;text-align:center;font-size:12px;font-weight:700;padding:3px 0;border-radius:6px;background:var(--mixbg);color:var(--sub)}
.pill.up{background:var(--upbg);color:var(--up)} .pill.down{background:var(--downbg);color:var(--down)}
.mrow p{margin:0 0 4px;font-size:15.5px}
.mrow .sectors{font-size:13px;color:var(--muted)}
.disclaimer{font-size:12px;color:var(--muted);margin:14px 0 0}
footer{margin-top:56px;padding-top:18px;border-top:1px solid var(--rule);font-size:12px;color:var(--muted);line-height:1.7}
footer a{color:var(--sub)}
.archive li{padding:12px 0;border-bottom:1px solid var(--rule);list-style:none}
.archive ul{padding:0}
.archive a{text-decoration:none;font-size:16px}
@media (max-width:520px){h1{font-size:32px}.item h3{font-size:18px}.top p{font-size:16px}}
"""

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Serif+KR:wght@700;800;900&display=swap">')


def _links_html(item, limit: int = 4) -> str:
    links = [l for l in item.links if l["url"].startswith(("http://", "https://"))]
    shown = " ".join(
        f'<a href="{escape(l["url"], quote=True)}" target="_blank" rel="noopener">{escape(l["name"])}</a>'
        for l in links[:limit])
    more = f' 외 {len(links) - limit}곳' if len(links) > limit else ""
    return shown + more


def _item_html(item: SummaryItem) -> str:
    n = item.outlet_count
    count = f'<span class="count">{n}개 언론</span>' if n >= 2 else '<span class="count">단독 보도</span>'
    tag = f'<div class="tag">{escape(item.tag)}</div>' if item.tag else ""
    if item.points:
        body = "<ul>" + "".join(f"<li>{escape(p)}</li>" for p in item.points) + "</ul>"
    else:
        body = f'<p class="lead">{escape(item.summary)}</p>' if item.summary else ""
    return (f'<article class="item">{tag}<h3>{escape(item.headline)}</h3>{body}'
            f'<div class="src">{count}<span>{_links_html(item)}</span></div></article>')


def _top3_html(items: list[SummaryItem]) -> str:
    if not items:
        return ""
    lis = "".join(f'<li><div><p>{escape(i.headline)}</p><div class="src">{_links_html(i, 3)}</div></div></li>'
                  for i in items)
    return (f'<section id="top" class="top"><h2 class="sec">오늘의 핵심 <small>TOP 3</small></h2>'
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
        return "<span>요약 없음 · 원문 제목 모음</span>"
    when = f"<span>{escape(briefing.summarized_at)} 정리</span>" if briefing.summarized_at else ""
    return f"<span>요약 {escape(_model_label(briefing.model))}</span>{when}"


def _market_html(briefing: Briefing) -> str:
    if not (briefing.market_overview or briefing.market_items):
        return ""
    cls = {"상승 요인": "up", "하락 요인": "down"}
    short = {"상승 요인": "상승", "하락 요인": "하락", "혼재": "혼재"}
    rows = "".join(
        f'<div class="mrow"><span class="pill {cls.get(m.direction, "")}">{escape(short.get(m.direction, m.direction))}</span>'
        f'<div><p>{escape(m.text)}</p>{f"<div class=sectors>{escape(m.sectors)}</div>" if m.sectors else ""}</div></div>'
        for m in briefing.market_items)
    return (f'<section id="market" class="market"><h2 class="sec">증시 영향 <small>MARKET</small></h2>'
            f'<p class="ov">{escape(briefing.market_overview)}</p>{rows}'
            '<p class="disclaimer">뉴스를 바탕으로 한 일반적인 시장 분석이며 투자 권유가 아닙니다. 투자 판단과 책임은 본인에게 있습니다.</p>'
            '</section>')


FOOTER = ("각 항목은 여러 언론의 공개된 기사 제목과 요약문을 바탕으로 정리했으며, 기사 원문을 싣지 않습니다. "
          "요약에는 오류가 있을 수 있으니 중요한 내용은 출처 링크의 원문을 확인해 주세요. "
          "'N개 언론'은 서로 다른 언론사 N곳이 같은 사건을 보도했다는 뜻입니다.")


def app_head(base: str) -> str:
    """폰 '홈 화면에 추가'용 태그. base 는 docs 폴더까지의 상대 경로 ("" 또는 "../")."""
    return (f'<link rel="manifest" href="{base}manifest.webmanifest">'
            f'<link rel="apple-touch-icon" href="{base}apple-touch-icon.png">'
            '<meta name="theme-color" content="#0b3d91">'
            '<meta name="apple-mobile-web-app-capable" content="yes">'
            '<meta name="apple-mobile-web-app-title" content="팩트브리핑">'
            f'<script>if("serviceWorker" in navigator)navigator.serviceWorker.register("{base}sw.js");</script>')


def build_html(date_label: str, briefing: Briefing, notice: str = "", nav: str = "",
               app_base: str | None = None) -> str:
    tabs = ['<a href="#top">핵심</a>'] if briefing.top3 else []
    body = [_top3_html(briefing.top3)]
    for sec in briefing.sections:
        short = "경제인·기업" if sec["id"] == "people" else sec["name"]
        tabs.append(f'<a href="#s-{escape(sec["id"])}">{escape(short)}</a>')
        items = "".join(_item_html(it) for it in sec["items"]) or "<p class='notice'>최근 24시간 내 수집된 기사가 없습니다.</p>"
        body.append(f'<section id="s-{escape(sec["id"])}"><h2 class="sec">{escape(sec["name"])}'
                    f'<small>{len(sec["items"])}건</small></h2>{items}</section>')
    market = _market_html(briefing)
    if market:
        tabs.append('<a href="#market">증시 영향</a>')
    if nav:
        tabs.append(nav)
    notice_html = f'<p class="notice">{escape(notice)}</p>' if notice else ""
    head_extra = (FONTS + app_head(app_base)) if app_base is not None else ""
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>글로벌 팩트 브리핑 · {escape(date_label)}</title>
<meta name="description" content="세계 주요 뉴스와 경제인 동향, 증시 영향을 매일 아침 정리합니다.">
<style>{CSS}</style>{head_extra}</head>
<body><div class="wrap">
<header class="mast">
<div class="kicker">Global Fact Briefing</div>
<h1>글로벌 팩트 브리핑</h1>
<div class="meta"><span>{escape(date_label)}</span>{_byline(briefing)}</div>
</header>
<nav class="tabs">{''.join(tabs)}</nav>
{notice_html}
{''.join(body)}
{market}
<footer>{escape(FOOTER)}</footer>
</div></body></html>"""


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


def save_site(docs_dir: Path, date_key: str, date_label: str, briefing: Briefing, notice: str = "") -> Path:
    archive = docs_dir / "archive"
    data = docs_dir / "data"
    archive.mkdir(parents=True, exist_ok=True)
    data.mkdir(parents=True, exist_ok=True)

    # 1) 데이터(JSON) 저장
    payload = {
        "date": date_key,
        "ai_used": briefing.ai_used,
        "model": briefing.model,
        "summarized_at": briefing.summarized_at,
        "market_impact": {"overview": briefing.market_overview,
                          "items": [asdict(m) for m in briefing.market_items]},
        "top3": [asdict(i) for i in briefing.top3],
        "sections": [{"id": s["id"], "name": s["name"], "items": [asdict(i) for i in s["items"]]}
                     for s in briefing.sections],
    }
    (data / f"{date_key}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2) 오늘 페이지 + 보관본
    (docs_dir / "index.html").write_text(
        build_html(date_label, briefing, notice, nav='<a href="archive/">지난 브리핑</a>', app_base=""),
        encoding="utf-8")
    (archive / f"{date_key}.html").write_text(
        build_html(date_label, briefing, notice, nav='<a href="./">지난 브리핑</a><a href="../">오늘</a>', app_base="../"),
        encoding="utf-8")

    # 3) 보관 목록 페이지
    days = sorted((p.stem for p in archive.glob("????-??-??.html")), reverse=True)
    links = "".join(f'<li><a href="{d}.html">{d}</a></li>' for d in days)
    (archive / "index.html").write_text(
        f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>지난 브리핑</title><style>{CSS}</style>{FONTS}{app_head("../")}</head><body><div class="wrap">'
        f'<header class="mast"><div class="kicker">Archive</div><h1>지난 브리핑</h1></header>'
        f'<nav class="tabs"><a href="../">오늘의 브리핑</a></nav><div class="archive"><ul>{links}</ul></div></div></body></html>',
        encoding="utf-8")
    return docs_dir / "index.html"

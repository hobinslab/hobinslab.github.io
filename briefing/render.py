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

# 쿠팡 파트너스: 맨 아래 footer 끝에 작은 글씨로만 붙음 (뉴스·속보 화면은 그대로).
# COUPANG_URL 은 파트너스 가입 후 받은 내 링크 (비어 있으면 고지 문구만 표시).
COUPANG_URL = ""
COUPANG_NOTE = "이 사이트는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."


def _coupang_js() -> str:
    link = ""
    if COUPANG_URL.startswith("https://"):
        link = (f'<a href="{escape(COUPANG_URL)}" target="_blank" rel="sponsored noopener" '
                'style="color:inherit">쿠팡 둘러보기</a> · ')
    html = f'<div class="ad-note" style="margin-top:6px;font-size:11px;opacity:.7">{link}{escape(COUPANG_NOTE)}</div>'
    return ("<script>(function(){var f=document.querySelector('footer');if(f)f.insertAdjacentHTML('beforeend',"
            + json.dumps(html).replace("</", "<\\/") + ")})();</script>")


SPY += _coupang_js()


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
    if item.points:
        body = "<ul>" + "".join(f"<li>{escape(p)}</li>" for p in item.points) + "</ul>"
    else:
        body = f'<p class="lead">{escape(item.summary)}</p>' if item.summary else ""
    return (f'<article class="item">{tag}<h3>{escape(item.headline)}</h3>{body}'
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


def _market_html(briefing: Briefing) -> str:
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
        f'<div><p>{escape(m.text)}</p>{f"<div class=sectors>{escape(m.sectors)}</div>" if m.sectors else ""}</div></div>'
        for m in briefing.market_items)
    return (f'<section id="market" class="market card"><h2 class="sec">증시 영향 <small>MARKET</small></h2>'
            f'{stats}<p class="ov">{escape(briefing.market_overview)}</p>{rows}'
            '<p class="disclaimer">뉴스를 바탕으로 한 일반적인 시장 분석이며 투자 권유가 아닙니다. 투자 판단과 책임은 본인에게 있습니다.</p>'
            '</section>')


def _usage_html(briefing: Briefing, docs_dir: Path | None, date_key: str, limits: dict | None) -> str:
    """사이트 맨 아래 'AI 사용 기록' 카드: 오늘 토큰, 이번 달 합계, Claude 한도."""
    rows = []
    t = briefing.tokens or {}
    if briefing.ai_used and t:
        approx = "약 " if t.get("estimated") else ""
        note = " (추정)" if t.get("estimated") else ""
        rows.append(("오늘", f"{escape(_model_label(briefing.model))} · 입력 {approx}{t.get('in', 0):,} / "
                             f"출력 {approx}{t.get('out', 0):,} 토큰{note}"))
    elif not briefing.ai_used:
        rows.append(("오늘", "아직 AI 요약 전"))
    if docs_dir is not None and date_key:
        month = date_key[:7]
        stat = {"gemini": [0, 0], "claude": [0, 0]}
        claude_log = []  # Claude(구독)로 요약한 날마다 한 줄씩
        for f in sorted((docs_dir / "data").glob(f"{month}-*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                continue
            if not d.get("ai_used"):
                continue
            k = "gemini" if str(d.get("model", "")).lower().startswith("gemini") else "claude"
            tk = d.get("tokens") or {}
            stat[k][0] += 1
            stat[k][1] += int(tk.get("in", 0)) + int(tk.get("out", 0))
            if k == "claude":
                claude_log.append((d.get("summarized_at") or f.stem,
                                   _model_label(d.get("model")),
                                   int(tk.get("in", 0)) + int(tk.get("out", 0))))
        rows.append(("이번 달", f"Gemini {stat['gemini'][0]}회 · {stat['gemini'][1]:,} 토큰 / "
                               f"Claude {stat['claude'][0]}회 · 약 {stat['claude'][1]:,} 토큰"))
        if docs_dir is not None and date_key:
            log = "".join(f"<li>{escape(w)} · {escape(m)} · 약 {n:,} 토큰</li>" for w, m, n in reversed(claude_log))
            rows.append(("Claude 요약한 날", f"<ul class=ulog>{log}</ul>" if log else "이번 달 아직 없음"))
    if limits:
        per = int(limits.get("max_articles_per_section", 12))
        cap = int(limits.get("max_prompt_chars", 30000))
        rows.append(("Claude 한도", f"하루 최대 1번 (07:40, Gemini 실패한 날만) · 나라별 기사 {per}개 · "
                                   f"입력 최대 {cap:,}자 (약 {round(cap / 1.3):,} 토큰)"))
    if not rows:
        return ""
    body = "".join(f'<div class="urow"><span>{a}</span><span>{b}</span></div>' for a, b in rows)
    return f'<section id="usage" class="usage card"><h2 class="sec">AI 사용 기록</h2>{body}</section>'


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
               app_base: str | None = None, usage_html: str = "") -> str:
    tabs = ['<a href="#top">핵심</a>'] if briefing.top3 else []
    body = [_top3_html(briefing.top3)]
    for sec in briefing.sections:
        short = "경제인·기업" if sec["id"] == "people" else sec["name"]
        tabs.append(f'<a href="#s-{escape(sec["id"])}">{escape(short)}</a>')
        items = "".join(_item_html(it) for it in sec["items"]) or "<p class='notice'>최근 24시간 내 수집된 기사가 없습니다.</p>"
        body.append(f'<section id="s-{escape(sec["id"])}" class="card"><h2 class="sec">{escape(sec["name"])}'
                    f'<small>{len(sec["items"])}건</small></h2>{items}</section>')
    market = _market_html(briefing)
    if market:
        tabs.append('<a href="#market">증시 영향</a>')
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
{usage_html}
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

    # 1) 데이터(JSON) 저장
    payload = {
        "date": date_key,
        "ai_used": briefing.ai_used,
        "model": briefing.model,
        "summarized_at": briefing.summarized_at,
        "tokens": briefing.tokens,
        "market_impact": {"overview": briefing.market_overview,
                          "items": [asdict(m) for m in briefing.market_items]},
        "top3": [asdict(i) for i in briefing.top3],
        "sections": [{"id": s["id"], "name": s["name"], "items": [asdict(i) for i in s["items"]]}
                     for s in briefing.sections],
    }
    (data / f"{date_key}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2) 오늘 페이지 + 보관본
    usage = _usage_html(briefing, docs_dir, date_key, limits)
    (docs_dir / "index.html").write_text(
        build_html(date_label, briefing, notice, nav='<span style="display:flex;gap:6px;white-space:nowrap"><a class="pillbtn" href="now.html" style="padding:8px 13px">⚡ 지금 뉴스</a><a class="pillbtn" href="archive/" style="background:var(--chip);color:var(--ink);padding:8px 13px">지난 브리핑</a></span>', app_base="", usage_html=usage),
        encoding="utf-8")
    # 속보 칸(1시간마다 따로 갱신됨)도 첫 화면 맨 위에 다시 붙여 줍니다.
    try:
        from datetime import datetime, timezone
        from .breaking import load_state, patch_index
        patch_index(docs_dir / "index.html", load_state(data / "breaking.json"), datetime.now(timezone.utc))
    except Exception as e:  # 속보 칸 때문에 아침 브리핑이 실패하면 안 됨
        print(f"   (속보 칸 붙이기 건너뜀: {e})")
    (archive / f"{date_key}.html").write_text(
        build_html(date_label, briefing, notice, nav='<a class="pillbtn" href="../">오늘 브리핑</a>', app_base="../", usage_html=usage),
        encoding="utf-8")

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

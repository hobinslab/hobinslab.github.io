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
body{font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;
     max-width:760px;margin:0 auto;padding:24px 16px;color:#1f2328;background:#fff;line-height:1.6}
h1{font-size:24px;margin:0 0 4px} .date{color:#656d76;margin:0 0 20px}
h2{font-size:19px;border-bottom:2px solid #1f2328;padding-bottom:6px;margin:32px 0 12px}
.item{margin:0 0 18px} .item h3{font-size:16px;margin:0 0 4px}
.item p{margin:0 0 6px} .tag{color:#0969da;font-size:13px;font-weight:600}
.badge{display:inline-block;font-size:12px;padding:1px 8px;border-radius:10px;margin-left:6px;vertical-align:middle}
.multi{background:#dafbe1;color:#116329} .single{background:#f6f8fa;color:#656d76}
.links{font-size:13px;color:#656d76} .links a{color:#0969da;text-decoration:none;margin-right:8px}
.notice{background:#fff8c5;padding:10px 14px;border-radius:6px;font-size:14px}
footer{margin-top:40px;font-size:12px;color:#656d76;border-top:1px solid #d0d7de;padding-top:12px}
nav a{font-size:14px;color:#0969da}
.top3{background:#f0f6ff;border:1px solid #c8dcff;border-radius:10px;padding:14px 18px;margin:8px 0 8px}
.top3 h2{border:none;margin:0 0 8px;padding:0;font-size:17px}
.top3 ol{margin:0;padding-left:20px} .top3 li{margin:0 0 8px;font-weight:600}
.top3 .links{font-weight:400}
.item ul{margin:4px 0 6px;padding-left:18px} .item li{margin:0 0 2px}
details summary{cursor:pointer;color:#656d76;font-size:13px}
"""


def _links_html(item: SummaryItem) -> str:
    return " ".join(
        f'<a href="{escape(l["url"], quote=True)}" target="_blank" rel="noopener">{escape(l["name"])} ↗</a>'
        for l in item.links if l["url"].startswith(("http://", "https://"))
    )


def _item_html(item: SummaryItem) -> str:
    n = item.outlet_count
    badge = (f'<span class="badge multi">{n}개 언론 보도</span>' if item.verified
             else '<span class="badge single">단일 출처</span>')
    tag = f'<div class="tag">{escape(item.tag)}</div>' if item.tag else ""
    if item.points:
        body = "<ul>" + "".join(f"<li>{escape(p)}</li>" for p in item.points) + "</ul>"
    else:
        body = f"<p>{escape(item.summary)}</p>" if item.summary else ""
    return (f'<div class="item">{tag}<h3>{escape(item.headline)}{badge}</h3>{body}'
            f'<div class="links">출처: {_links_html(item)}</div></div>')


def _top3_html(items: list[SummaryItem]) -> str:
    if not items:
        return ""
    lis = "".join(f'<li>{escape(i.headline)}<div class="links">{_links_html(i)}</div></li>' for i in items)
    return f'<div class="top3"><h2>⚡ 오늘 꼭 알아야 할 3가지</h2><ol>{lis}</ol></div>'


FOOTER = ("각 항목은 원문 기사의 제목과 공개 소개문을 바탕으로 정리한 것이며, 원문 전문을 싣지 않습니다. "
          "AI 요약은 틀릴 수 있으니 정확한 내용은 출처 링크의 원문을 확인해 주세요. "
          "'N개 언론 보도'는 서로 다른 언론사 N곳이 같은 사건을 다뤘다는 뜻입니다.")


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
    body = [_top3_html(briefing.top3)]
    for sec in briefing.sections:
        body.append(f"<h2>{escape(sec['name'])}</h2>")
        if sec["items"]:
            body.extend(_item_html(it) for it in sec["items"])
        else:
            body.append("<p>최근 24시간 내 수집된 기사가 없습니다.</p>")
    notice_html = f'<p class="notice">{escape(notice)}</p>' if notice else ""
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>글로벌 팩트 브리핑 · {escape(date_label)}</title>
<style>{CSS}</style>{app_head(app_base) if app_base is not None else ""}</head>
<body>
<h1>🌏 글로벌 팩트 브리핑</h1>
<p class="date">{escape(date_label)} · 세계 주요 언론 보도를 사실 중심으로 묶어 정리했습니다</p>
{nav}{notice_html}
{''.join(body)}
<footer>{escape(FOOTER)}</footer>
</body></html>"""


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
            for l in it.links:
                out.append(f"  · {l['name']}: {l['url']}")
            out.append("")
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
        "top3": [asdict(i) for i in briefing.top3],
        "sections": [{"id": s["id"], "name": s["name"], "items": [asdict(i) for i in s["items"]]}
                     for s in briefing.sections],
    }
    (data / f"{date_key}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2) 오늘 페이지 + 보관본
    (docs_dir / "index.html").write_text(
        build_html(date_label, briefing, notice, nav='<nav><a href="archive/">지난 브리핑 보기 →</a></nav>', app_base=""),
        encoding="utf-8")
    (archive / f"{date_key}.html").write_text(
        build_html(date_label, briefing, notice, nav='<nav><a href="./">← 목록</a></nav>', app_base="../"),
        encoding="utf-8")

    # 3) 보관 목록 페이지
    days = sorted((p.stem for p in archive.glob("????-??-??.html")), reverse=True)
    links = "".join(f'<li><a href="{d}.html">{d}</a></li>' for d in days)
    (archive / "index.html").write_text(
        f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>지난 브리핑</title><style>{CSS}</style>{app_head("../")}</head><body>'
        f'<h1>지난 브리핑</h1><nav><a href="../">← 오늘의 브리핑</a></nav><ul>{links}</ul></body></html>',
        encoding="utf-8")
    return docs_dir / "index.html"

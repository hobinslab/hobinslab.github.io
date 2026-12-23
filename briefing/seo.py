"""카톡·인스타·검색엔진용 정보: 공유 미리보기(OG)·대표 주소(canonical)·JSON-LD 태그, robots.txt, sitemap.xml.

- 공유 이미지는 docs/og-image.png (1200×630) 한 장을 모든 화면이 같이 씁니다.
- now.html 은 검색에 안 나오게 해 둔 화면(noindex)이라 sitemap 에 넣지 않습니다.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

SITE_URL = "https://hobinslab.github.io/"
SITE_NAME = "팩트브리핑"
DESCRIPTION = "세계 주요 뉴스와 경제인 동향, 증시 영향을 매일 아침 정리합니다."


def _short(text: str, limit: int = 150) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def briefing_description(headlines: list[str]) -> str:
    """그날의 핵심 3가지를 공유 미리보기 설명으로. 없으면 기본 소개 문구."""
    return _short(" / ".join(h for h in headlines if h)) or DESCRIPTION


def head_tags(title: str, path: str = "", description: str = DESCRIPTION, day: str = "") -> str:
    """<head> 안에 넣을 태그. path 는 사이트 주소 뒤에 붙는 부분, day 는 날짜별 보관본일 때만 (예: 2026-12-23)."""
    url, image = SITE_URL + path, SITE_URL + "og-image.png"
    publisher = {"@type": "Organization", "name": SITE_NAME, "url": SITE_URL, "logo": SITE_URL + "icon-512.png"}
    if day:
        ld = {"@context": "https://schema.org", "@type": "Article", "headline": title, "description": description,
              "datePublished": day, "image": image, "url": url, "mainEntityOfPage": url, "inLanguage": "ko",
              "author": publisher, "publisher": publisher}
    else:
        ld = {"@context": "https://schema.org", "@type": "WebPage", "name": title, "description": description,
              "url": url, "image": image, "inLanguage": "ko", "publisher": publisher,
              "isPartOf": {"@type": "WebSite", "name": SITE_NAME, "url": SITE_URL}}
    props = [("og:type", "article" if day else "website"), ("og:site_name", SITE_NAME), ("og:locale", "ko_KR"),
             ("og:title", title), ("og:description", description), ("og:url", url), ("og:image", image),
             ("og:image:width", "1200"), ("og:image:height", "630")]
    names = [("description", description), ("twitter:card", "summary_large_image"), ("twitter:title", title),
             ("twitter:description", description), ("twitter:image", image)]
    return ("".join(f'<meta name="{k}" content="{escape(v, quote=True)}">' for k, v in names)
            + "".join(f'<meta property="{k}" content="{escape(v, quote=True)}">' for k, v in props)
            + f'<link rel="canonical" href="{url}"><link rel="icon" href="{SITE_URL}favicon.ico" sizes="any">'
            # "</script>" 같은 글자가 제목에 있어도 태그가 깨지지 않게 < 를 바꿔 씀
            + '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c") + "</script>")


def write_site_files(docs_dir: Path) -> None:
    """robots.txt 와 sitemap.xml 을 만듭니다. 아침 브리핑 때마다 새 보관본이 목록에 추가됩니다."""
    days = sorted((p.stem for p in (docs_dir / "archive").glob("????-??-??.html")), reverse=True)
    pages = [(p, days[0] if days else "") for p in ("", "market.html", "archive/")]
    pages += [(f"archive/{d}.html", d) for d in days]
    rows = "".join(f"<url><loc>{SITE_URL}{p}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>\n" for p, d in pages)
    (docs_dir / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + rows + "</urlset>\n", encoding="utf-8")
    (docs_dir / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}sitemap.xml\n", encoding="utf-8")

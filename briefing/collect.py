"""1단계: RSS 피드에서 기사를 모으고, 날짜로 거르고, 중복을 합칩니다.

여기서 하는 일
- 기사 '전문'은 가져오지 않습니다. 제목 + 짧은 소개문 + 링크 + 발행시각만 씁니다.
- 최근 N시간(hours_window) 안에 나온 기사만 남깁니다. (당일 필터)
- 같은 주소(URL)이거나 제목이 거의 같은 기사는 하나로 합치고,
  "몇 개 언론사가 보도했는지"를 기록합니다. (교차검증용)
"""

from __future__ import annotations

import html
import re
import socket
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher

import feedparser

USER_AGENT = "Mozilla/5.0 (compatible; WorldNewsBriefingBot/0.1)"
socket.setdefaulttimeout(20)  # 응답 없는 사이트 때문에 멈추지 않도록 20초 제한


@dataclass
class Source:
    name: str  # 언론사/피드 이름
    url: str   # 원문 링크


@dataclass
class Article:
    title: str
    snippet: str
    published: datetime            # UTC 기준
    sources: list[Source] = field(default_factory=list)
    tag: str = ""                  # 인물/기업 섹션에서 "누구에 대한 기사인지"

    @property
    def source_count(self) -> int:
        return len({s.name for s in self.sources})


# ---------------------------------------------------------------------------
# 작은 도우미 함수들
# ---------------------------------------------------------------------------

TRACKING_PARAMS = ("utm_", "fbclid", "gclid", "ref", "cmpid")


def normalize_url(url: str) -> str:
    """추적용 꼬리표(utm_ 등)와 #뒤를 지워서 같은 기사 주소를 똑같이 만듭니다."""
    parts = urllib.parse.urlsplit(url.strip())
    query = [
        (k, v)
        for k, v in urllib.parse.parse_qsl(parts.query)
        if not k.lower().startswith(TRACKING_PARAMS)
    ]
    return urllib.parse.urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"),
         urllib.parse.urlencode(query), "")
    )


def clean_text(raw: str, max_chars: int) -> str:
    """HTML 태그를 지우고, 글자 수를 잘라서 AI 비용을 줄입니다."""
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0] + "…"
    return text


def split_google_title(title: str, entry) -> tuple[str, str | None]:
    """Google News 제목은 '기사 제목 - 언론사' 형태라서 언론사 이름을 분리합니다."""
    publisher = None
    src = entry.get("source")
    if isinstance(src, dict):
        publisher = src.get("title")
    if publisher and title.endswith(" - " + publisher):
        title = title[: -len(" - " + publisher)]
    return title.strip(), publisher


GOOGLE_ITEM = re.compile(
    r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>(?:\s|&nbsp;|\xa0)*<font[^>]*>(.*?)</font>', re.S)


def parse_google_cluster(raw_summary: str) -> list[tuple[str, str, str]]:
    """Google News 소개문에는 '같은 사건을 다룬 다른 언론사 기사' 목록이 들어 있어요.
    이걸 (링크, 제목, 언론사) 목록으로 꺼내면 교차검증 출처가 늘어납니다."""
    text = html.unescape(raw_summary or "")
    out = []
    for url, title, pub in GOOGLE_ITEM.findall(text):
        title = clean_text(title, 200)
        pub = clean_text(pub, 60)
        if url.startswith(("http://", "https://")) and title:
            out.append((url, title, pub))
    return out


def entry_time(entry) -> datetime | None:
    """기사의 발행 시각을 UTC로 읽습니다. 없으면 None."""
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime(*t[:6], tzinfo=timezone.utc)
    return None


def title_key(title: str) -> str:
    return re.sub(r"[^\w]+", " ", title.lower()).strip()


# ---------------------------------------------------------------------------
# 수집
# ---------------------------------------------------------------------------

def fetch_feed(feed: dict, settings: dict, now: datetime, log=print) -> list[Article]:
    """피드 하나를 읽어서 '최근 N시간' 기사만 Article 목록으로 돌려줍니다."""
    cutoff = now - timedelta(hours=settings["hours_window"])
    parsed = feedparser.parse(feed["url"], agent=USER_AGENT)
    if parsed.bozo and not parsed.entries:
        import time
        time.sleep(3)  # 가끔 생기는 일시적 오류는 한 번 더 시도
        parsed = feedparser.parse(feed["url"], agent=USER_AGENT)

    if parsed.bozo and not parsed.entries:
        log(f"   ⚠️  '{feed['name']}' 피드를 읽지 못했어요: {parsed.bozo_exception}")
        return []

    articles: list[Article] = []
    skipped_old = skipped_no_date = 0
    for entry in parsed.entries:
        published = entry_time(entry)
        if published is None:
            skipped_no_date += 1   # 날짜가 없으면 '오늘 기사'인지 확인할 수 없어 제외
            continue
        if published < cutoff or published > now + timedelta(hours=1):
            skipped_old += 1
            continue
        link = entry.get("link")
        if not link or not link.startswith(("http://", "https://")):
            continue

        title, publisher = split_google_title(clean_text(entry.get("title", ""), 300), entry)
        if any(k in title for k in settings.get("exclude_keywords", [])):
            continue

        sources = [Source(name=publisher or feed["name"], url=link)]
        snippet = clean_text(entry.get("summary", ""), settings["snippet_max_chars"])
        if "news.google.com" in feed["url"]:
            cluster = parse_google_cluster(entry.get("summary", ""))
            if cluster:
                # 첫 번째는 대표 기사, 나머지는 같은 사건을 다룬 다른 언론사
                related = []
                for url, rtitle, pub in cluster[1:]:
                    if pub and all(src.name != pub for src in sources):
                        sources.append(Source(name=pub, url=url))
                        related.append(f"{rtitle} ({pub})")
                snippet = clean_text("관련 보도: " + " / ".join(related), settings["snippet_max_chars"]) if related else ""

        articles.append(Article(title=title, snippet=snippet, published=published, sources=sources))
        if len(articles) >= settings["max_items_per_feed"]:
            break

    log(f"   · {feed['name']}: {len(articles)}건 (오래된 기사 {skipped_old}건, "
        f"날짜 없음 {skipped_no_date}건 제외)")
    return articles


def deduplicate(articles: list[Article], similarity: float) -> list[Article]:
    """같은 URL / 거의 같은 제목의 기사를 하나로 합치고 출처를 모읍니다."""
    merged: list[Article] = []
    url_index: dict[str, Article] = {}

    for art in sorted(articles, key=lambda a: a.published, reverse=True):
        url = normalize_url(art.sources[0].url)
        if url in url_index:
            continue  # 완전히 같은 기사

        twin = None
        key = title_key(art.title)
        for kept in merged:
            if SequenceMatcher(None, key, title_key(kept.title)).ratio() >= similarity:
                twin = kept
                break

        if twin:
            # 다른 언론사가 같은 내용을 보도 → 출처만 추가 (복수 출처 = 교차검증 근거)
            if all(s.url != art.sources[0].url for s in twin.sources):
                twin.sources.extend(art.sources)
            if len(art.snippet) > len(twin.snippet):
                twin.snippet = art.snippet
        else:
            merged.append(art)
            twin = art
        url_index[url] = twin

    return merged


def rank_and_cut(articles: list[Article], limit: int, max_per_outlet: int = 99) -> list[Article]:
    """여러 언론사가 다룬 기사 → 최신 기사 순으로 정렬하고 개수를 제한합니다.
    한 언론사(예: 연합뉴스)가 섹션을 도배하지 않도록 언론사당 개수도 제한합니다."""
    articles.sort(key=lambda a: (a.source_count, a.published), reverse=True)
    picked, per_outlet = [], {}
    for a in articles:
        main = a.sources[0].name
        if per_outlet.get(main, 0) >= max_per_outlet:
            continue
        per_outlet[main] = per_outlet.get(main, 0) + 1
        picked.append(a)
        if len(picked) >= limit:
            break
    return picked


META_DESC = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?:og:description|description|twitter:description)["\'][^>]*>', re.I)
META_CONTENT = re.compile(r'content=["\']([^"\']+)["\']', re.I)


def fetch_article_summary(url: str, max_chars: int) -> str:
    """기사 페이지에서 언론사가 직접 공개한 요약 문구(og:description)를 읽어 옵니다.
    기사 본문을 저장하지 않고, AI가 내용을 더 잘 이해하도록 입력에만 씁니다."""
    import urllib.request
    if "news.google.com" in url:
        return ""  # Google News 링크는 중간 페이지라 읽을 수 없음
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=8) as resp:
            if "html" not in resp.headers.get("Content-Type", ""):
                return ""
            page = resp.read(300_000).decode(resp.headers.get_content_charset() or "utf-8", "ignore")
    except Exception:
        return ""
    best = ""
    for tag in META_DESC.findall(page):
        m = META_CONTENT.search(tag)
        if m:
            text = clean_text(m.group(1), max_chars)
            if len(text) > len(best):
                best = text
    return best


def enrich(articles: list[Article], settings: dict) -> int:
    if not settings.get("fetch_article_summary") or not articles:
        return 0
    max_chars = settings.get("article_summary_max_chars", 400)
    with ThreadPoolExecutor(max_workers=16) as ex:   # 기사 페이지를 동시에 여러 개 읽어서 빨리 끝냄
        descs = list(ex.map(lambda a: fetch_article_summary(a.sources[0].url, max_chars), articles))
    n = 0
    for a, desc in zip(articles, descs):
        if desc and desc not in a.snippet and len(desc) > 40:
            a.snippet = clean_text(f"{desc} {a.snippet}".strip(), max_chars + 200)
            n += 1
    return n


def fetch_feeds(feeds: list[dict], settings: dict, now: datetime, log=print) -> list[list[Article]]:
    """피드 여러 개를 동시에 읽습니다. 결과 순서는 feeds 순서 그대로.
    (구글이 막지 않도록 한 번에 5개까지만)"""
    if not feeds:
        return []
    with ThreadPoolExecutor(max_workers=5) as ex:
        return list(ex.map(lambda f: fetch_feed(f, settings, now, log), feeds))


def collect_section(feeds: list[dict], settings: dict, now: datetime, log=print) -> list[Article]:
    all_articles: list[Article] = []
    for arts in fetch_feeds(feeds, settings, now, log):
        all_articles.extend(arts)
    unique = deduplicate(all_articles, settings["title_similarity"])
    picked = rank_and_cut(unique, settings["max_items_per_section"], settings.get("max_per_outlet", 99))
    n = enrich(picked, settings)
    log(f"   → 중복 정리 후 {len(unique)}건 중 {len(picked)}건 선택 (기사 요약문 추가 {n}건)")
    return picked


def google_news_search_url(query: str) -> str:
    """검색어로 Google News RSS 주소를 만듭니다. when:1d = 최근 하루."""
    q = urllib.parse.quote_plus(f"{query} when:1d")
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


def collect_people_companies(cfg: dict, settings: dict, now: datetime, log=print) -> list[Article]:
    per_entity = dict(settings, max_items_per_feed=cfg.get("max_items_per_entity", 4))
    all_articles: list[Article] = []
    feeds = [{"name": f"Google News: {ent['name']}", "url": ent.get("url") or google_news_search_url(ent["query"])}
             for ent in cfg["entities"]]
    for ent, arts in zip(cfg["entities"], fetch_feeds(feeds, per_entity, now, log)):
        for art in arts:
            art.tag = ent["name"]
            all_articles.append(art)
    unique = deduplicate(all_articles, settings["title_similarity"])
    log(f"   → 중복 정리 후 {len(unique)}건")
    # 인물/기업은 대상이 많아서 섹션 한도를 2배로
    return rank_and_cut(unique, settings["max_items_per_section"] * 2, settings.get("max_per_outlet", 99) * 2)

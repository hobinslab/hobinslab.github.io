"""속보 감지: 아침 브리핑과 따로, 하루에 여러 번 '큰 사건'이 터졌는지 확인합니다.

규칙 (돈 안 드는 단순 계산, AI 안 씀)
- 여러 나라의 Google News 첫 화면(영어판들)에 '같은 사건'이 한꺼번에 올라오면 큰 사건으로 봅니다.
  · 같은 기사 주소를 공유하거나 제목 단어가 많이 겹치면 같은 사건
  · N개 나라판 이상 + 언론사 M곳 이상 + 최근 몇 시간 안에 새로 나타난 사건만
- 한국: 서로 다른 언론사 여러 곳이 같은 사건에 [속보] 제목을 단 경우
- 한 번 띄운 사건은 다시 띄우지 않고, 하루 최대 개수도 제한합니다.

요약 (선택)
- ⚠️ 속보 요약은 오직 Gemini 무료 API만 씁니다. Claude 는 절대 쓰지 않습니다
  (이 파일에는 Claude/Anthropic 코드가 아예 없고, 워크플로에도 Claude 키를 넘기지 않습니다).
- Gemini 가 실패하면 제목 + 출처 링크만 보여 주고, 다음 실행 때 다시 요약을 시도합니다.

저장: docs/data/breaking.json  (아침 브리핑 파일은 건드리지 않습니다)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import feedparser

from .collect import USER_AGENT, clean_text, entry_time, normalize_url, parse_google_cluster, split_google_title
from .gemini_opts import thinking_options
from .hangul import outlet, to_hangul

KST = ZoneInfo("Asia/Seoul")
SEEN_HOURS = 30       # 안 띄운 사건을 마지막으로 본 뒤 기억해 두는 시간
FLAGGED_HOURS = 48    # 이미 띄운 속보를 기억해 두는 시간 (아래 개수·용량 제한과 상관없이 보관)
MAX_SEEN = 1500       # 기억해 둘 사건 수
MAX_BYTES = 400_000   # breaking.json 최대 크기
MAX_SEEN_URLS = 200   # 사건 하나당 기억해 둘 기사 주소 수
MARK = ("<!--BREAKING-->", "<!--/BREAKING-->")
USAGE_MARK = ("<!--BKUSAGE-->", "<!--/BKUSAGE-->")

STOP = set("""a an the and or but of to in on at for from by with as is are was were be been has have had it its this that
these those after over into about than then will would could should can may might says said say new news live update updates
latest video watch photos what who why how when where amid against more most up out off not no his her their they them he she
we you our your us just now today yesterday first two three one year years day days week report reports""".split())


# ---------------------------------------------------------------------------
# 수집
# ---------------------------------------------------------------------------

def _words(title: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", title.lower()) if len(w) >= 3 and w not in STOP}


def _bigrams(title: str) -> set[str]:
    t = re.sub(r"\[[^\]]*\]|[^\w]", "", title)
    return {t[i:i + 2] for i in range(len(t) - 1)}


def _url_key(url: str) -> str:
    """기사 주소를 짧은 지문으로 바꿉니다. (Google News 주소는 300자가 넘어서 그대로 두면 파일이 1MB가 됨)"""
    return hashlib.sha1(normalize_url(url).encode()).hexdigest()[:12]


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def fetch_items(feed: dict, now: datetime, hours: float, log=print) -> list[dict] | None:
    """피드 하나에서 최근 기사들을 [{title, url, outlet, published, related:[...]}] 로 읽습니다.
    피드를 아예 못 읽었으면 None (최근 기사가 없는 것과 구분)."""
    parsed = feedparser.parse(feed["url"], agent=USER_AGENT)
    if not parsed.entries:
        time.sleep(2)
        parsed = feedparser.parse(feed["url"], agent=USER_AGENT)
    if not parsed.entries:
        log(f"   ⚠️  '{feed['name']}' 읽기 실패: {parsed.get('bozo_exception', '기사가 하나도 없음')}")
        return None
    cutoff = now - timedelta(hours=hours)
    out = []
    for e in parsed.entries[: feed.get("max_items", 40)]:
        pub = entry_time(e)
        link = e.get("link") or ""
        if not pub or pub < cutoff or pub > now + timedelta(hours=1) or not link.startswith("http"):
            continue
        title, publisher = split_google_title(clean_text(e.get("title", ""), 300), e)
        related = []
        if "news.google.com" in feed["url"]:
            for url, rtitle, pub_name in parse_google_cluster(e.get("summary", ""))[1:]:
                related.append({"title": rtitle, "url": url, "outlet": pub_name})
        out.append({"title": title, "url": link, "outlet": publisher or feed["name"], "published": pub,
                    "related": related, "feed": feed["name"]})
    log(f"   · {feed['name']}: {len(out)}건")
    return out


class _Groups:
    """같은 사건 기사들을 묶는 간단한 묶음표 (union-find)."""

    def __init__(self, n):
        self.p = list(range(n))

    def find(self, i):
        while self.p[i] != i:
            self.p[i] = self.p[self.p[i]]
            i = self.p[i]
        return i

    def join(self, a, b):
        self.p[self.find(a)] = self.find(b)


def cluster(items: list[dict], sim, threshold: float) -> list[list[dict]]:
    g = _Groups(len(items))
    by_url: dict[str, int] = {}
    for i, it in enumerate(items):
        for u in [it["url"]] + [r["url"] for r in it["related"]]:
            k = normalize_url(u)
            if k in by_url:
                g.join(i, by_url[k])
            else:
                by_url[k] = i
    keys = [sim(it["title"]) for it in items]
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if g.find(i) != g.find(j) and _jaccard(keys[i], keys[j]) >= threshold:
                g.join(i, j)
    groups: dict[int, list[dict]] = {}
    for i, it in enumerate(items):
        groups.setdefault(g.find(i), []).append(it)
    return list(groups.values())


def summarize_group(group: list[dict], kind: str, sim) -> dict:
    outlets, links, seen = set(), [], set()
    for it in sorted(group, key=lambda x: x["published"], reverse=True):
        for name, url in [(it["outlet"], it["url"])] + [(r["outlet"], r["url"]) for r in it["related"]]:
            if name:
                outlets.add(name)
            if name and name not in seen and url.startswith("http"):
                seen.add(name)
                links.append({"name": name, "url": url})
    main = max(group, key=lambda x: (len(x["related"]), x["published"]))
    titles = []
    for it in group:
        for t in [it["title"]] + [r["title"] for r in it["related"]]:
            if t not in titles:
                titles.append(t)
    words = set()
    for t in titles[:12]:
        words |= sim(t)
    return {
        "kind": kind,
        "title": re.sub(r"^\s*\[[^\]]*속보[^\]]*\]\s*", "", main["title"]),
        "editions": sorted({it["feed"] for it in group}),
        "outlets": len(outlets),
        "newest": max(it["published"] for it in group),
        "oldest": min(it["published"] for it in group),
        "links": links[:8],
        "titles": titles[:12],
        "urls": sorted({_url_key(l["url"]) for l in links} | {_url_key(it["url"]) for it in group}),
        "words": sorted(words),
    }


# ---------------------------------------------------------------------------
# 상태 (이미 본 사건 / 띄운 속보 / Gemini 사용 기록)
# ---------------------------------------------------------------------------

def load_state(path: Path) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    d.setdefault("seen", [])
    d.setdefault("items", [])
    d.setdefault("usage", [])
    for s in d["seen"]:  # 예전 파일에 통째로 저장된 긴 주소는 지문으로 바꿈
        s["urls"] = [_url_key(u) if u.startswith("http") else u for u in s.get("urls", [])]
    return d


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def trim_seen(state: dict, now: datetime) -> None:
    """'이미 본 사건' 기록이 시간·개수·파일 크기 상한을 넘지 않게 줄입니다.
    넘치면 오래전에 마지막으로 본, 안 띄운 사건부터 지웁니다. 이미 띄운 속보는 48시간 동안 항상 남깁니다."""
    def recent(s, hours):
        return datetime.fromisoformat(s["last_seen"]) >= now - timedelta(hours=hours)

    flagged = [s for s in state["seen"] if s["flagged"] and recent(s, FLAGGED_HOURS)]
    others = sorted((s for s in state["seen"] if not s["flagged"] and recent(s, SEEN_HOURS)),
                    key=lambda s: s["last_seen"], reverse=True)[:max(0, MAX_SEEN - len(flagged))]
    room = MAX_BYTES - len(_dump({**state, "seen": flagged}).encode())
    kept = []
    for s in others:   # 최근 것부터 담음
        room -= len(_dump(s).encode()) + 1
        if room < 0:
            break
        kept.append(s)
    state["seen"] = kept[::-1] + flagged


def _same_story(story: dict, seen: dict) -> bool:
    if set(story["urls"]) & set(seen.get("urls", [])):
        return True
    return _jaccard(set(story["words"]), set(seen.get("words", []))) >= 0.35


def detect(state: dict, groups: list[dict], cfg: dict, now: datetime, log=print) -> list[dict]:
    """새로 '큰 사건'이 된 묶음만 골라 속보 목록에 추가합니다."""
    bootstrap = not state["seen"]  # 처음 실행: 지금 떠 있는 사건은 '이미 본 것'으로만 기록
    new_items = []
    today = now.astimezone(KST).strftime("%Y-%m-%d")
    flagged_today = sum(1 for it in state["items"] if it["detected_at"][:10] == today)
    for story in sorted(groups, key=lambda s: (len(s["editions"]), s["outlets"]), reverse=True):
        rule = cfg["rules"][story["kind"]]
        matches = [s for s in state["seen"] if s.get("kind") == story["kind"] and _same_story(story, s)]
        # 비슷한 사건이 여러 개면 '이미 띄운 것'을 먼저 봄 (같은 속보가 또 뜨지 않게)
        old = next((s for s in matches if s["flagged"]), matches[0] if matches else None)
        if old:
            known = set(old["urls"])
            old["urls"] = (old["urls"] + [u for u in story["urls"] if u not in known])[-MAX_SEEN_URLS:]
            old["last_seen"] = now.isoformat()
        else:
            first = (now - timedelta(days=1)) if bootstrap else now
            old = {"kind": story["kind"], "urls": story["urls"], "words": story["words"],
                   "first_seen": first.isoformat(), "last_seen": now.isoformat(), "flagged": False}
            state["seen"].append(old)
        big = (len(story["editions"]) >= rule.get("min_editions", 1) and story["outlets"] >= rule["min_outlets"])
        fresh = (now - story["newest"]) <= timedelta(hours=rule.get("fresh_hours", 3))
        young = (now - datetime.fromisoformat(old["first_seen"])) <= timedelta(hours=rule.get("max_age_hours", 6))
        if story["outlets"] >= 3:
            log(f"   {'★' if big and fresh and young and not old['flagged'] else '·'} [{story['kind']}] "
                f"나라판 {len(story['editions'])} · 언론 {story['outlets']} · {story['title'][:70]}")
            if os.getenv("BREAKING_DEBUG") and story["outlets"] >= 8:
                for t in story["titles"][:6]:
                    log(f"        - {t[:90]}")
        if not (big and fresh and young) or old["flagged"]:
            continue
        if flagged_today + len(new_items) >= cfg.get("max_per_day", 6):
            log("   (오늘 속보 최대 개수에 도달해서 더 띄우지 않습니다)")
            break
        old["flagged"] = True
        new_items.append({
            "id": hashlib.sha1(story["urls"][0].encode()).hexdigest()[:10],
            "kind": story["kind"],
            "detected_at": now.astimezone(KST).isoformat(timespec="minutes"),
            "published_at": story["oldest"].astimezone(KST).isoformat(timespec="minutes"),
            "title": story["title"],
            "editions": len(story["editions"]),
            "outlets": story["outlets"],
            "links": story["links"],
            "titles": story["titles"],
            "title_ko": "", "points": [], "model": "", "tries": 0,
        })
    state["items"].extend(new_items)
    week_ago = (now - timedelta(days=7)).astimezone(KST).isoformat()
    state["items"] = [it for it in state["items"] if it["detected_at"] >= week_ago[:16]]
    if bootstrap:
        log("   (처음 실행이라 지금 떠 있는 사건들은 기준으로만 기록했어요)")
    return new_items


# ---------------------------------------------------------------------------
# Gemini 요약 (Gemini 전용. 실패하면 요약 없이 두고 다음 실행 때 다시 시도)
# ---------------------------------------------------------------------------

GEMINI_PROMPT = """당신은 한국 독자를 위한 국제 뉴스 속보 편집자입니다. 각 속보마다 여러 언론의 기사 제목들이 주어집니다.
각 속보를 한국어로 정리하세요.
- title_ko: 핵심을 담은 한국어 제목 한 줄 (30자 안팎, 낚시성 표현 금지)
- points: 3~4줄. 무슨 일이 있었는지, 핵심 디테일(수치·누가 무엇을 말했는지), 배경이나 앞으로의 쟁점. 각 줄 한 문장, "~했다"체.
- 한 속보에는 하나의 사건만 씁니다. 제목들 중 다른 사건을 다룬 것이 섞여 있으면 가장 많은 제목이 다룬 사건만 정리하고 나머지는 무시하세요.
- 사건을 이해하는 데 꼭 필요하지 않은 학력·가족·나이·외모 같은 개인 정보를 인물 수식어로 붙이지 마세요.
- 주어진 제목들에 있는 사실만 쓰고, 지어내지 마세요. 확실하지 않으면 "~라고 보도됐다"처럼 씁니다. 외국어는 자연스러운 한국어로 번역합니다.
- 한자와 일본 글자는 쓰지 말고 한글로만 씁니다(미국, 북한, 여당처럼 풀어 쓰기).
반드시 {"items": [{"id": "...", "title_ko": "...", "points": ["..."]}]} 형식의 JSON 하나만 출력하세요."""

SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "string"}, "title_ko": {"type": "string"},
                       "points": {"type": "array", "items": {"type": "string"}}},
        "required": ["id", "title_ko", "points"]}}},
    "required": ["items"],
}


def summarize_pending(state: dict, cfg: dict, now: datetime, log=print) -> None:
    max_tries = cfg.get("max_summary_tries", 12)
    pending = [it for it in state["items"] if not it["points"] and it["tries"] < max_tries]
    if not pending:
        return
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        log("   ⚠️  GEMINI_API_KEY 가 없어서 요약은 건너뛰고 제목·링크만 보여 줍니다.")
        return
    from google import genai
    from google.genai import errors, types

    lines = []
    for it in pending:
        it["tries"] += 1
        lines.append(f"[id: {it['id']}] ({it['outlets']}개 언론)")
        lines += [f"- {t}" for t in it["titles"][:10]]
        lines.append("")
    prompt = "\n".join(lines)
    client = genai.Client()

    def ask(model: str):
        thinking = thinking_options(model, cfg.get("gemini_thinking", "low"))

        def call(opts):
            return client.models.generate_content(
                model=model, contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=GEMINI_PROMPT, response_mime_type="application/json",
                    response_json_schema=SCHEMA, max_output_tokens=4000,
                    thinking_config=types.ThinkingConfig(**opts) if opts else None))

        try:
            return call(thinking)
        except errors.ClientError as e:
            if e.code != 400 or not thinking:
                raise
            return call(None)  # 생각 단계 지정이 거절되면 빼고 한 번 더

    for model in cfg["gemini_models"]:
        for attempt, wait in enumerate([0] + list(cfg.get("retry_waits_sec", [10, 30]))):
            if wait:
                time.sleep(wait)
            try:
                resp = ask(model)
                data = json.loads(resp.text or "")
            except Exception as e:
                msg = str(e)
                log(f"   ⚠️  {model} 실패: {type(e).__name__}: {msg[:150]}")
                if any(c in msg for c in ("503", "UNAVAILABLE", "500", "INTERNAL")):
                    continue  # 잠깐 쉬고 같은 모델로 다시
                break  # 한도 초과·모델 없음 등 → 다음 모델
            meta = resp.usage_metadata
            tin = (meta.prompt_token_count or 0) if meta else 0
            tout = ((meta.candidates_token_count or 0) + (meta.thoughts_token_count or 0)) if meta else 0
            by_id = {d.get("id"): d for d in data.get("items", []) if isinstance(d, dict)}
            done = 0
            for it in pending:
                d = by_id.get(it["id"])
                pts = [to_hangul(p.strip()) for p in (d or {}).get("points", []) if isinstance(p, str) and p.strip()][:4]
                if pts:
                    it.update(points=pts, title_ko=to_hangul((d.get("title_ko") or "").strip()), model=model)
                    done += 1
            state["usage"].append({"at": now.astimezone(KST).isoformat(timespec="minutes"), "model": model,
                                   "in": tin, "out": tout, "items": done})
            log(f"   ✓ {model} 로 속보 {done}건 요약 (입력 {tin:,} / 출력 {tout:,} 토큰)")
            return
    log("   ⚠️  Gemini 요약 실패 → 제목·링크만 보여 주고 다음 실행 때 다시 시도합니다.")


# ---------------------------------------------------------------------------
# 화면 (사이트 맨 위 '속보' 칸 + 'AI 사용 기록' 줄)
# ---------------------------------------------------------------------------

STALE_HOURS = 6   # 마지막 확인이 이보다 오래되면 '오래된 확인'이라고 표시 (GitHub 예약은 보통 3~6시간 간격으로 돎)
STALE_JS = """<script>(function(){var e=document.getElementById("bkchk");if(!e)return;
var h=(Date.now()-Date.parse(e.getAttribute("data-at")))/36e5;
if(h>=%d){var b=document.createElement("b");b.style.color="#b4570b";b.textContent=" · ⚠️ 오래된 확인 ("+Math.floor(h)+"시간 전)";e.appendChild(b)}})();</script>""" % STALE_HOURS


def section_html(state: dict, now: datetime, show_hours: int = 24) -> str:
    since = (now - timedelta(hours=show_hours)).astimezone(KST).isoformat()[:16]
    items = sorted((it for it in state.get("items", []) if it["detected_at"] >= since),
                   key=lambda x: x["detected_at"], reverse=True)
    last = state.get("last_checked", "")
    # 페이지는 미리 만들어 둔 파일이라, 얼마나 지났는지는 보는 사람 화면에서 계산 (STALE_JS)
    hm = (f'<span id="bkchk" data-at="{escape(last, quote=True)}">{datetime.fromisoformat(last).strftime("%m/%d %H:%M")}</span>'
          if last else "")
    checked = f"마지막 확인 {hm}" if last else "곧 확인"
    failed = bool(state.get("check_failed_at"))   # 가장 최근 확인 때 뉴스를 못 읽었음
    if failed:
        checked = "방금 확인 실패 · " + checked
    style = ("<style>.breaking{border:1.5px solid rgba(209,53,43,.35)}.breaking h2.sec{color:#d1352b}"
             ".breaking.calm{border-color:rgba(255,255,255,.55);padding:14px 20px}.breaking.calm h2.sec{font-size:16px;margin:0}"
             ".bkmeta{font-size:12.5px;font-weight:700;color:#d1352b;margin-bottom:6px;display:flex;align-items:center;gap:6px;flex-wrap:wrap}"
             ".bkdot{width:8px;height:8px;border-radius:50%;background:#d1352b;display:inline-block}"
             ".calm .bkdot{background:#0e8a55}.bknone{font-size:13.5px;color:var(--sub);margin:4px 0 0}"
             ".bkcalm{display:flex;align-items:center;font-size:14px;font-weight:700;color:var(--sub)}.bkcalm .brand b{margin-right:10px}"
             ".bkby{font-weight:600;color:var(--muted);background:var(--chip);padding:2px 8px;border-radius:999px}</style>")
    # [주석 보관] 예전 '속보 없음' 안내 문구:
    # if not items:
    #     return (f'{style}<section id="breaking" class="breaking calm card"><h2 class="sec">속보 <small>{checked}</small></h2>'
    #             f'<p class="bknone"><span class="bkdot"></span> 지금은 큰 속보 없음. 큰일이 터지면 여기에 바로 떠요.</p></section>')
    if not items:  # 속보 없을 때: 로고 + 한 줄만
        hm = f" · 마지막 확인 {hm}" if last else ""
        return (f'{style}<section id="breaking" class="breaking calm card"><div class="bkcalm">'
                f'<span class="brand"><b>F</b></span><span>{"속보 확인 실패 · 다음에 다시 확인" if failed else "특이 속보 없음"}{hm}</span></div></section>{STALE_JS}')
    rows = []
    for it in items:
        t = datetime.fromisoformat(it["detected_at"]).strftime("%m/%d %H:%M")
        pub = it.get("published_at")
        when = f'{datetime.fromisoformat(pub).strftime("%m/%d %H:%M")} 첫 보도 · ' if pub else ""
        head = to_hangul(it["title_ko"] or it["title"])
        if it["points"]:
            body = "<ul>" + "".join(f"<li>{escape(p)}</li>" for p in it["points"]) + "</ul>"
            by = f'<span class="bkby">Gemini 요약</span>'
        else:
            body = f'<p class="lead">원문 제목: {escape(to_hangul(it["title"]))}</p>' if it["title_ko"] else ""
            by = '<span class="bkby">요약 준비 중</span>'
        links = " ".join(f'<a href="{escape(l["url"], quote=True)}" target="_blank" rel="noopener">{escape(outlet(l["name"]))}</a>'
                         for l in it["links"][:5] if l["url"].startswith("http"))
        scope = f'{it["editions"]}개 나라판 · ' if it.get("kind") == "global" else ""
        rows.append(f'<article class="item"><div class="bkmeta"><span class="bkdot"></span>{when}{t} 감지 · {scope}'
                    f'{it["outlets"]}개 언론 {by}</div><h3>{escape(head)}</h3>{body}'
                    f'<div class="src"><span>{links}</span></div></article>')
    return (f'{style}<section id="breaking" class="breaking card"><h2 class="sec">속보 <small>최근 {show_hours}시간 · {checked}</small></h2>'
            f'{"".join(rows)}</section>{STALE_JS}')


def usage_row_html(state: dict, now: datetime) -> str:
    month = now.astimezone(KST).strftime("%Y-%m")
    u = [x for x in state.get("usage", []) if x["at"].startswith(month)]
    toks = sum(x["in"] + x["out"] for x in u)
    text = f"Gemini 무료 {len(u)}회 · {toks:,} 토큰 (이번 달) · Claude 안 씀" if u else "이번 달 아직 없음 · Claude 안 씀"
    return f'<div class="urow"><span>속보 요약</span><span>{text}</span></div>'


def patch_index(index: Path, state: dict, now: datetime, show_hours: int = 24) -> bool:
    """사이트 첫 화면에서 속보 칸과 사용 기록 한 줄만 바꿉니다. 아침 브리핑 내용은 그대로 둡니다."""
    if not index.exists():
        return False
    html = index.read_text(encoding="utf-8")
    html = _put(html, MARK, section_html(state, now, show_hours), anchor="</header>", after=True)
    # AI 사용 기록 칸은 사이트에서 뺐음 (usage_report.py 로 채팅 보고). 예전 페이지에 남아 있으면 지움.
    # [주석 보관] 예전 코드: 사용 기록 카드에 속보 사용량 한 줄 끼워 넣기
    # html = _put(html, USAGE_MARK, usage_row_html(state, now), anchor='<h2 class="sec">AI 사용 기록</h2>', after=True)
    html = re.sub(r'<section id="usage" class="usage card">.*?</section>', "", html, count=1, flags=re.S)
    index.write_text(html, encoding="utf-8")
    return True


def _put(html: str, mark: tuple[str, str], content: str, anchor: str, after: bool) -> str:
    start, end = mark
    block = f"{start}{content}{end}"
    if start in html and end in html:
        a, rest = html.split(start, 1)
        _, b = rest.split(end, 1)
        return a + block + b
    if anchor in html:
        return html.replace(anchor, anchor + block if after else block + anchor, 1)
    return html


def _trim_usage(state: dict, now: datetime) -> None:
    keep = (now - timedelta(days=62)).astimezone(KST).isoformat()[:7]
    state["usage"] = [x for x in state["usage"] if x["at"][:7] >= keep]


def run(root: Path, cfg: dict, render_only: bool = False, log=print) -> None:
    now = datetime.now(timezone.utc)
    path = root / "docs" / "data" / "breaking.json"
    state = load_state(path)
    if not render_only:
        stories, failed = [], False
        for kind, rule in cfg["rules"].items():
            if not rule.get("enabled", True):
                continue
            log(f"\n📡 [{kind}] 헤드라인 확인 중...")
            items = []
            results = [fetch_items(feed, now, rule.get("window_hours", 6), log) for feed in rule["feeds"]]
            if all(r is None for r in results):
                failed = True
                log(f"   ⚠️  [{kind}] 피드를 하나도 못 읽어서 이번에는 확인하지 못했습니다.")
            for r in results:
                items.extend(r or [])
            if rule.get("title_must_contain"):
                keys = rule["title_must_contain"]
                items = [it for it in items if any(k in it["title"] for k in keys)]
                for it in items:  # Google 묶음 속 다른 언론사 제목도 같은 조건으로
                    it["related"] = [r for r in it["related"] if any(k in r["title"] for k in keys)]
            sim = _bigrams if rule.get("match") == "chars" else _words
            groups = cluster(items, sim, rule.get("similarity", 0.4))
            stories += [summarize_group(g, kind, sim) for g in groups]
        log("\n🔎 판정")
        new = detect(state, stories, cfg, now, log)
        log(f"\n🚨 새 속보: {len(new)}건")
        summarize_pending(state, cfg, now, log)
        checked_at = now.astimezone(KST).isoformat(timespec="minutes")
        if failed:  # 못 읽었는데 '특이 속보 없음'으로 보이지 않게, 마지막 확인 시각은 그대로 둠
            state["check_failed_at"] = checked_at
        else:
            state["last_checked"] = checked_at
            state.pop("check_failed_at", None)
        _trim_usage(state, now)
        trim_seen(state, now)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_dump(state), encoding="utf-8")
    patch_index(root / "docs" / "index.html", state, now, cfg.get("show_hours", 24))

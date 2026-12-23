"""2단계: 모든 기사를 '한 번에 통째로' AI에게 보내 하나의 브리핑으로 요약합니다.

결과 모양
- 오늘 꼭 알아야 할 3가지 (맨 위 3줄 요약)
- 나라/섹션별 '이슈' 묶음: 같은 사건 기사들을 하나로 묶고, 핵심 사실 3줄로 정리

비용·정확성 장치
- 하루 AI 호출은 딱 1번. (제미나이 무료 한도 안에서 충분)
- 기사 본문이 아니라 제목 + 짧은 소개문만 보냅니다.
- AI는 링크를 쓰지 않고 '기사 번호'만 답합니다. 실제 링크는 프로그램이 붙여서
  AI가 가짜 링크를 만들 수 없습니다.
- 답변 형식(JSON 틀)을 고정해서 항상 같은 모양으로 받습니다.
- AI가 실패하면 자동으로 '제목 모음' 모드로 넘어가서 사이트는 항상 갱신됩니다.

AI 선택: config.yaml 의 llm.provider 가 "gemini"(기본, 무료) 또는 "claude"

파일 나눔: 작성 규칙·형식 = prompts.py / 데이터 모양 = models.py / AI 호출 = llm.py /
          입력 만들기·결과 해석·흐름 = 이 파일
"""

from __future__ import annotations

import json

from .collect import Article
from .hangul import clean, to_hangul
from .llm import api_key_present, call_claude, call_gemini  # noqa: F401  (예전 import 경로 유지)
from .models import Briefing, MarketItem, SummaryItem, Usage  # noqa: F401
from .prompts import SYSTEM_PROMPT, output_schema, strict_schema  # noqa: F401

# ---------------------------------------------------------------------------
# 입력 만들기 / 결과 해석
# ---------------------------------------------------------------------------

def build_prompt(sections: list[dict], llm_cfg: dict, extra: str = "") -> tuple[str, list[Article]]:
    """모든 섹션의 기사에 전체 일련번호 [1], [2]... 를 붙여 하나의 입력으로 만듭니다."""
    numbered: list[Article] = []
    lines = [
        f"아래는 오늘 수집한 기사 목록입니다. 섹션마다 중요한 이슈를 최대 {llm_cfg['max_issues_per_section']}개까지 "
        f"(section_id 가 people 인 섹션만 최대 {llm_cfg.get('max_issues_people', 10)}개까지) 골라 정리하세요.",
        "섹션 순서와 section_id 는 그대로 유지하세요.",
        "",
    ]
    for sec in sections:
        lines.append(f"===== 섹션: {sec['name']} (section_id: {sec['id']}) =====")
        for a in sec["articles"]:
            numbered.append(a)
            i = len(numbered)
            outlets = ", ".join(sorted({s.name for s in a.sources})[:6])
            tag = f" [대상: {a.tag}]" if a.tag else ""
            lines.append(f"[{i}]{tag} ({a.source_count}개 언론: {outlets})")
            lines.append(f"제목: {a.title}")
            if a.snippet:
                lines.append(f"소개: {a.snippet}")
        lines.append("")
    if extra:  # 시장 흐름 숫자, 최근 이슈 목록 (짧은 참고 자료)
        lines.append(extra)
    return "\n".join(lines), numbered


def kst_iso(dt) -> str:
    """UTC 시간을 한국 시간 '2026-12-09T06:30' 형태로 바꿉니다."""
    from zoneinfo import ZoneInfo
    return dt.astimezone(ZoneInfo("Asia/Seoul")).isoformat(timespec="minutes")[:16] if dt else ""


def published_for(source_ids, numbered: list[Article]) -> str:
    """이슈의 근거 기사들 중 가장 먼저 올라온 시간 (= 이 뉴스가 처음 나온 시간)."""
    times = [numbered[sid - 1].published for sid in source_ids or []
             if isinstance(sid, int) and 1 <= sid <= len(numbered)]
    return kst_iso(min(times)) if times else ""


def links_for(source_ids, numbered: list[Article], max_links: int = 6) -> tuple[list[dict], str]:
    links, tags, seen = [], [], set()
    for sid in source_ids or []:
        if isinstance(sid, int) and 1 <= sid <= len(numbered):
            art = numbered[sid - 1]
            if art.tag and art.tag not in tags:
                tags.append(art.tag)
            for s in art.sources:
                if s.url not in seen and s.name not in {l["name"] for l in links}:
                    seen.add(s.url)
                    links.append({"name": s.name, "url": s.url})
    return links[:max_links], ", ".join(tags)


def drop_shared_sources(data: dict, sections: list[dict], numbered: list[Article], log=print) -> dict:
    """같은 기사가 여러 나라 섹션 카드의 출처로 겹쳐 붙는 것을 막습니다 (AI 호출 없음).
    겹친 기사는 그 기사가 원래 속한 섹션의 카드(없으면 먼저 나온 카드)에만 남기고 나머지에서는 뺍니다.
    - 뺐을 때 출처가 하나도 안 남는 카드는 그대로 둡니다 (근거 없는 카드가 되면 안 됨).
    - 경제인·기업(people)은 나라 섹션과 같은 사건을 사람 중심으로 다시 다루는 칸이라 겹쳐도 됩니다."""
    home, n = {}, 0
    for sec in sections:
        for _ in sec["articles"]:
            n += 1
            home[n] = sec["id"]

    def valid(iss) -> list[int]:
        return [i for i in iss.get("source_ids") or [] if isinstance(i, int) and i in home]

    cards = [(sec.get("section_id"), iss) for sec in data.get("sections") or [] if sec.get("section_id") != "people"
             for iss in sec.get("issues") or []]
    owner: dict[str, tuple[bool, str]] = {}   # 기사 주소 → (원래 섹션인지, 맡은 섹션)
    for sid, iss in cards:
        for i in valid(iss):
            url, at_home = numbered[i - 1].sources[0].url, home[i] == sid
            if url not in owner or (at_home and not owner[url][0]):
                owner[url] = (at_home, sid)
    for sid, iss in cards:
        ids = valid(iss)
        kept = [i for i in ids if owner[numbered[i - 1].sources[0].url][1] == sid]
        if kept and len(kept) < len(ids):
            log(f"   🔗 다른 섹션 카드와 겹친 출처 {len(ids) - len(kept)}건 뺌: {str(iss.get('title', ''))[:40]}")
            iss["source_ids"] = kept
    return data


def split_mixed_issues(data: dict, numbered: list[Article], log=print) -> dict:
    """서로 관련 없는 기사들이 한 카드에 섞였는지 프로그램으로 점검합니다 (AI 호출 없음, 토큰 0).
    섞였으면 그 카드의 AI 요약은 버리고, 이야기별로 나눠 원문 제목·소개문 카드로 바꿉니다."""
    from .mixcheck import is_korean, story_groups, translate_ko
    for sec in data.get("sections") or []:
        new_issues = []
        for iss in sec.get("issues") or []:
            ids = []
            for sid in iss.get("source_ids") or []:
                if isinstance(sid, int) and 1 <= sid <= len(numbered) and sid not in ids:
                    ids.append(sid)
            groups = story_groups([f"{numbered[i - 1].title} {numbered[i - 1].snippet or ''}" for i in ids],
                                  [numbered[i - 1].tag for i in ids]) \
                if len(ids) >= 2 else [ids]
            if len(groups) < 2:
                new_issues.append(iss)
                continue
            log(f"   ⚠️  섞인 카드 감지 → 이야기별로 나눔: {str(iss.get('title', ''))[:40]} ({len(groups)}묶음)")
            for g in groups:
                a = numbered[ids[g[0]] - 1]
                new_issues.append({"title": a.title, "points": [a.snippet] if a.snippet else [],
                                   "source_ids": [ids[k] for k in g], "_raw": True})
        sec["issues"] = new_issues
    # 나뉜 카드가 외국어 원문이면 한국어로 번역 (Gemini 가벼운 모델 1회, 나뉜 카드가 있을 때만)
    raw = [iss for sec in data.get("sections") or [] for iss in sec.get("issues") or []
           if iss.pop("_raw", False) and not is_korean(iss["title"])]
    tr = translate_ko([{"i": n, "title": iss["title"], "snippet": (iss["points"] or [""])[0]}
                       for n, iss in enumerate(raw)], log)
    for n, iss in enumerate(raw):
        if n in tr:
            iss["title"] = str(tr[n]["title"]).strip()
            point = str(tr[n].get("point") or "").strip()
            iss["points"] = [point] if point else []
    return data


def parse_result(data: dict, sections: list[dict], numbered: list[Article]) -> Briefing:
    data = split_mixed_issues(data, numbered)
    data = clean(drop_shared_sources(data, sections, numbered))   # 남은 한자를 한글로
    top3 = []
    for t in data.get("top3", [])[:3]:
        links, _ = links_for(t.get("source_ids"), numbered, 3)
        if links and t.get("text"):
            top3.append(SummaryItem(headline=t["text"], links=links,
                                    published=published_for(t.get("source_ids"), numbered)))

    by_id = {s.get("section_id"): s.get("issues", []) for s in data.get("sections", [])}
    out_sections = []
    for sec in sections:
        items = []
        for iss in by_id.get(sec["id"], []):
            links, tag = links_for(iss.get("source_ids"), numbered)
            if not links:
                continue  # 근거 링크 없는 요약은 싣지 않음
            points = [p.strip() for p in iss.get("points", []) if p and p.strip()][:3]
            items.append(SummaryItem(headline=iss.get("title", "").strip(), points=points, links=links, tag=tag,
                                     published=published_for(iss.get("source_ids"), numbered),
                                     prev=str(iss.get("prev") or "").strip(),
                                     change=str(iss.get("change") or "").strip()))
        out_sections.append({"id": sec["id"], "name": sec["name"], "items": items})
    mi = data.get("market_impact") or {}
    market_items = []
    for m in (mi.get("items") or [])[:6]:
        links, _ = links_for(m.get("source_ids"), numbered, 3)
        if m.get("text"):
            market_items.append(MarketItem(text=m["text"], direction=m.get("direction", "혼재"),
                                           sectors=m.get("sectors", ""), links=links,
                                           tickers=(m.get("tickers") or "").strip(),
                                           horizon=(m.get("horizon") or "").strip(),
                                           risk=(m.get("risk") or "").strip()))
    return Briefing(top3=top3, sections=out_sections, ai_used=True, summarized_at=now_kst_label(),
                    market_overview=(mi.get("overview") or "").strip(), market_items=market_items,
                    market_flow=(mi.get("flow") or "").strip())


def now_kst_label() -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("Asia/Seoul")).strftime("%m월 %d일 %H:%M")


def headlines_only(sections: list[dict], per_section: int) -> Briefing:
    """AI 없이: 원문 제목과 소개문을 그대로 보여 줍니다."""
    out = []
    for sec in sections:
        items = [
            SummaryItem(headline=to_hangul(a.title), summary=to_hangul(a.snippet),
                        links=[{"name": s.name, "url": s.url} for s in a.sources][:6], tag=a.tag,
                        published=kst_iso(a.published))
            for a in sec["articles"][:per_section]
        ]
        out.append({"id": sec["id"], "name": sec["name"], "items": items})
    return Briefing(top3=[], sections=out, ai_used=False)


def make_briefing(sections: list[dict], llm_cfg: dict, usage: Usage, use_llm: bool, log=print,
                  extra: str = "") -> Briefing:
    per_section_fallback = llm_cfg.get("fallback_items_per_section", 8)
    if not use_llm or not any(s["articles"] for s in sections):
        return headlines_only(sections, per_section_fallback)

    provider = llm_cfg.get("provider", "gemini")
    prompt, numbered = build_prompt(sections, llm_cfg, extra)
    schema = output_schema([s["id"] for s in sections])
    caller = call_gemini if provider == "gemini" else call_claude
    models = llm_cfg["gemini_models"] if provider == "gemini" else [llm_cfg["claude_model"]]

    import time

    def call_with_retry(model):
        """서버가 바쁘다(503)·한도 초과(429) 같은 일시적 오류면 잠깐 쉬었다가 다시 시도."""
        waits = llm_cfg.get("retry_waits_sec", [20, 60])
        for attempt in range(len(waits) + 1):
            try:
                return caller(model, prompt, schema, llm_cfg, usage)
            except Exception as e:
                msg = str(e)
                temporary = any(c in msg for c in ("503", "UNAVAILABLE", "overloaded", "500", "INTERNAL"))
                if not temporary or attempt == len(waits):
                    raise
                log(f"   … {model} 서버가 바빠요. {waits[attempt]}초 뒤 다시 시도 ({attempt + 1}/{len(waits)})")
                time.sleep(waits[attempt])

    log(f"🤖 AI 통합 요약 중... (기사 {len(numbered)}건, 입력 약 {len(prompt):,}자)")
    for model in models:
        try:
            data = call_with_retry(model)
            briefing = parse_result(data, sections, numbered)
            briefing.model = model
            usage.model = model
            if not any(s["items"] for s in briefing.sections):
                raise RuntimeError("요약 결과가 비어 있음")
            log(f"   ✓ {model} 로 요약 완료")
            return briefing
        except Exception as e:  # 한도 초과·모델 없음·형식 오류 등 → 다음 모델로
            log(f"   ⚠️  {model} 실패: {type(e).__name__}: {str(e)[:200]}")

    log("   ⚠️  모든 AI 호출이 실패해서 오늘은 제목 모음으로 표시합니다.")
    return headlines_only(sections, per_section_fallback)


# ---------------------------------------------------------------------------
# AI가 실패한 날을 위한 '대신 요약' 지원
# ---------------------------------------------------------------------------

def limit_for_claude(sections: list[dict], limits: dict | None) -> list[dict]:
    """Claude 구독 사용량을 아끼려고, Claude에게 줄 기사 수와 글자 수를 한도 안으로 줄입니다 (원본은 그대로)."""
    from dataclasses import replace
    if not limits:
        return sections
    per = int(limits.get("max_articles_per_section", 12))
    snip = int(limits.get("snippet_max_chars", 200))
    cap = int(limits.get("max_prompt_chars", 30000))
    out = [{**s, "articles": [replace(a, snippet=(a.snippet or "")[:snip]) for a in s["articles"][:per]]}
           for s in sections]
    def size():
        return sum(len(a.title) + len(a.snippet or "") + 60 for s in out for a in s["articles"]) + 9000
    while size() > cap:
        biggest = max(out, key=lambda s: len(s["articles"]))
        if len(biggest["articles"]) <= 3:
            break
        biggest["articles"].pop()
    return out


def save_inputs(folder, date_key: str, date_label: str, sections: list[dict], llm_cfg: dict,
                claude_limits: dict | None = None, extra: str = "") -> None:
    """오늘 모은 기사(제목·소개문·링크)와 AI에게 보낼 입력문을 저장합니다.
    이 파일은 Claude 구독으로 요약할 때만 쓰이므로 claude_limits 한도만큼만 담습니다."""
    from pathlib import Path
    sections = limit_for_claude(sections, claude_limits)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    data = {
        "date_key": date_key,
        "date_label": date_label,
        "sections": [
            {"id": s["id"], "name": s["name"], "articles": [
                {"title": a.title, "snippet": a.snippet, "tag": a.tag, "published": a.published.isoformat(),
                 "sources": [{"name": x.name, "url": x.url} for x in a.sources]}
                for a in s["articles"]]}
            for s in sections],
    }
    (folder / f"{date_key}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    prompt, _ = build_prompt(sections, llm_cfg, extra)
    (folder / f"{date_key}.prompt.txt").write_text(
        "[작성 규칙]\n" + SYSTEM_PROMPT + "\n\n[출력 형식] 아래 JSON 스키마를 따르는 JSON 하나. 맨 위에 \"model\" 키로 요약한 AI 모델 이름도 넣으세요.\n"
        + json.dumps(output_schema([s["id"] for s in sections]), ensure_ascii=False) + "\n\n" + prompt,
        encoding="utf-8")


def load_inputs(path) -> tuple[str, str, list[dict]]:
    from datetime import datetime
    from pathlib import Path
    from .collect import Source
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    sections = []
    for s in data["sections"]:
        arts = [Article(title=a["title"], snippet=a["snippet"], tag=a.get("tag", ""),
                        published=datetime.fromisoformat(a["published"]),
                        sources=[Source(**x) for x in a["sources"]]) for a in s["articles"]]
        sections.append({"id": s["id"], "name": s["name"], "articles": arts})
    return data["date_key"], data["date_label"], sections

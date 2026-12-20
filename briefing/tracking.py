"""대형 이슈 추적: 매일 이슈 제목만 docs/data/issues.json 에 쌓고, 다음 날 요약 때 짧은 목록으로 같이 보냅니다.

- 저장: 날짜별 [{"title", "section", "chain"}]  (chain = "처음 나온 날#번호", 이어지는 이슈는 같은 chain)
- 다음 날 AI 입력: 직전 며칠치 제목 목록(최대 40줄 정도)만 붙입니다 → 토큰 증가 최소
- AI는 이어지는 이슈에 prev("P3" 같은 번호)와 change(전날 대비 변동 한 줄)만 적습니다.
- 'N일차'는 AI가 세지 않고 프로그램이 first 날짜로 계산합니다 (틀릴 일이 없음).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

FILE = "issues.json"


def _load(data_dir: Path) -> dict:
    try:
        return json.loads((data_dir / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _seed(data_dir: Path, date_key: str, days: int) -> dict:
    """처음 켰을 때 issues.json 이 없으면, 지난 날짜별 브리핑 데이터에서 제목만 뽑아 채웁니다."""
    hist = {}
    for f in sorted(data_dir.glob("20??-??-??.json")):
        if f.stem >= date_key:
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("ai_used"):
            hist[f.stem] = [{"title": i["headline"], "section": s["id"], "chain": f"{f.stem}#{n}"}
                            for s in d.get("sections", []) for n, i in enumerate(s.get("items", []), 1)]
    return dict(sorted(hist.items())[-days:])


def recent_refs(data_dir: Path, date_key: str, days: int = 3, per_section: int = 3, max_lines: int = 40) -> dict:
    """오늘 이전 며칠치 이슈를 P1, P2... 번호로. 같은 이슈가 여러 날 이어졌으면 가장 최근 것만."""
    data_dir = Path(data_dir)
    hist = _load(data_dir) if (data_dir / FILE).exists() else _seed(data_dir, date_key, days)
    past = sorted((d for d in hist if d < date_key), reverse=True)[:days]
    refs, seen = {}, set()
    for d in past:  # 최근 날짜부터
        counts: dict[str, int] = {}
        for e in hist[d]:
            if e.get("chain") in seen:
                continue
            sec = e.get("section", "")
            if counts.get(sec, 0) >= per_section:
                continue
            counts[sec] = counts.get(sec, 0) + 1
            seen.add(e.get("chain"))
            refs[f"P{len(refs) + 1}"] = {**e, "date": d}
            if len(refs) >= max_lines:
                return refs
    return refs


def day_no(first: str, date_key: str) -> int:
    try:
        return (date.fromisoformat(date_key) - date.fromisoformat(first)).days + 1
    except (TypeError, ValueError):
        return 1


def prompt_block(refs: dict, date_key: str) -> str:
    if not refs:
        return ""
    lines = ["===== 참고: 최근 며칠 이슈 목록 (오늘 이슈가 이 중 하나와 같은 사건이 이어지는 것이면 prev 에 번호를 적으세요) ====="]
    for r, e in refs.items():
        lines.append(f"{r} {e['date'][5:].replace('-', '/')} {e['title']}")
    return "\n".join(lines) + "\n"


def apply(briefing, refs: dict, date_key: str) -> None:
    """AI가 적은 prev 번호를 'N일차'로 바꿉니다. 모르는 번호는 무시."""
    for sec in briefing.sections:
        for it in sec["items"]:
            e = refs.get((it.prev or "").strip().upper())
            if e and e.get("chain"):
                it.chain = e["chain"]
                it.ongoing_day = max(2, day_no(e["chain"][:10], date_key))
            else:
                it.prev, it.change, it.ongoing_day = "", "", 0


def save_today(data_dir: Path, date_key: str, briefing, keep_days: int = 14) -> None:
    """오늘 이슈 제목을 기록 (같은 날 다시 돌면 덮어씀). AI 요약본일 때만."""
    if not briefing.ai_used:
        return
    data_dir = Path(data_dir)
    hist = _load(data_dir)
    rows = []
    for sec in briefing.sections:
        for it in sec["items"]:
            if it.headline:
                if not it.chain:
                    it.chain = f"{date_key}#{len(rows) + 1}"
                rows.append({"title": it.headline, "section": sec["id"], "chain": it.chain})
    hist[date_key] = rows
    for d in sorted(hist)[:-keep_days]:
        hist.pop(d, None)
    (data_dir / FILE).write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")


def attach_history(data_dir: Path, date_key: str, briefing) -> None:
    """이어지는 이슈(같은 chain)에 지난 일차 내용을 붙입니다 → 화면에서 1일차부터 옆으로 넘겨 보기.
    AI 호출 없음: issues.json 의 chain 기록 + 그날그날 저장된 docs/data/날짜.json 만 읽습니다."""
    data_dir = Path(data_dir)
    items = [it for sec in briefing.sections for it in sec["items"] if it.chain and it.ongoing_day >= 2]
    if not items:
        return
    hist = _load(data_dir)
    days: dict[str, dict] = {}  # 날짜 → {제목: 그날 카드}

    def day_items(d: str) -> dict:
        if d not in days:
            try:
                raw = json.loads((data_dir / f"{d}.json").read_text(encoding="utf-8"))
                days[d] = {i.get("headline"): i for s in raw.get("sections", []) for i in s.get("items", [])}
            except (OSError, ValueError):
                days[d] = {}
        return days[d]

    for it in items:
        first = it.chain[:10]
        out = []
        for d in sorted(x for x in hist if x < date_key):
            e = next((e for e in hist[d] if e.get("chain") == it.chain), None)
            if not e:
                continue
            old = day_items(d).get(e.get("title"), {})
            out.append({"date": d, "day": day_no(first, d), "headline": e.get("title", ""),
                        "points": (old.get("points") or ([old["summary"]] if old.get("summary") else []))[:3],
                        "change": old.get("change", "") if old.get("ongoing_day", 0) >= 2 else ""})
        it.history = out

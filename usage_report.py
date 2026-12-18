"""AI 사용 기록 보고 (사이트에는 안 띄우고, 매일 07:40 작업 보고 채팅에 붙여 넣는 용도)

사용법:  python usage_report.py            # 오늘 (한국 날짜)
         python usage_report.py 2026-12-22 # 특정 날짜
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).parent
DATA = ROOT / "docs" / "data"


def _read(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _kind(model: str) -> str:
    return "gemini" if str(model or "").lower().startswith("gemini") else "claude"


def report(date_key: str) -> str:
    month = date_key[:7]
    out = [f"[AI 사용 기록 · {date_key}]"]

    d = _read(DATA / f"{date_key}.json")
    t = d.get("tokens") or {}
    if d.get("ai_used"):
        approx = "약 " if t.get("estimated") else ""
        out.append(f"- 오늘 아침 브리핑: {d.get('model', '?')} · 입력 {approx}{t.get('in', 0):,} / 출력 {approx}{t.get('out', 0):,} 토큰"
                   + (" (추정)" if t.get("estimated") else ""))
    else:
        out.append("- 오늘 아침 브리핑: 아직 AI 요약 전 (제목 모음)")

    stat = {"gemini": [0, 0], "claude": [0, 0]}
    claude_days = []
    for f in sorted(DATA.glob(f"{month}-*.json")):
        x = _read(f)
        if not x.get("ai_used"):
            continue
        k = _kind(x.get("model"))
        tk = x.get("tokens") or {}
        n = int(tk.get("in", 0)) + int(tk.get("out", 0))
        stat[k][0] += 1
        stat[k][1] += n
        if k == "claude":
            claude_days.append(f"{f.stem} {x.get('model', 'claude')} 약 {n:,}")
    out.append(f"- 이번 달 아침 브리핑: Gemini {stat['gemini'][0]}회 · {stat['gemini'][1]:,} 토큰 / "
               f"Claude {stat['claude'][0]}회 · 약 {stat['claude'][1]:,} 토큰")
    out.append("- Claude 요약한 날: " + (", ".join(claude_days) if claude_days else "이번 달 없음"))

    bk = _read(DATA / "breaking.json")
    u = [x for x in bk.get("usage", []) if str(x.get("at", "")).startswith(month)]
    out.append(f"- 속보 요약 (이번 달): Gemini 무료 {len(u)}회 · {sum(x['in'] + x['out'] for x in u):,} 토큰 · Claude 안 씀")

    now = _read(DATA / "now.json")
    nt = now.get("tokens") or {}
    if nt:
        out.append(f"- 지금 뉴스 (마지막 1회): {now.get('model', '?')} · {int(nt.get('in', 0)) + int(nt.get('out', 0)):,} 토큰")

    try:
        lim = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")).get("claude_limits") or {}
        if lim:
            cap = int(lim.get("max_prompt_chars", 30000))
            out.append(f"- Claude 한도: 하루 최대 1번 (07:40, Gemini 실패한 날만) · 입력 최대 {cap:,}자 (약 {round(cap / 1.3):,} 토큰)")
    except Exception:
        pass
    return "\n".join(out)


if __name__ == "__main__":
    key = sys.argv[1] if len(sys.argv) > 1 else datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d")
    print(report(key))

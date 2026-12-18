"""주식시장 전체 흐름: 지수·환율·금리·원자재·업종 ETF 시세를 무료로 가져옵니다 (AI 안 씀, 토큰 0).

- 데이터: Yahoo Finance 공개 차트 주소 (키 필요 없음). 종목 목록은 config.yaml 의 market: 에서 고칩니다.
- 결과는 docs/data/market.json 에 저장되고, 주식시장 탭(docs/market.html)에 그려집니다.
- AI 요약에는 숫자 몇 줄(약 600자)만 같이 보내서 '전체 흐름' 해석을 받습니다.
- 가져오기가 실패하면 그 종목만 빠지고, 전부 실패해도 아침 브리핑은 그대로 진행됩니다.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=3mo&interval=1d"
UA = {"User-Agent": "Mozilla/5.0 (compatible; news-briefing/1.0)"}


def _pct(a: float, b: float) -> float | None:
    return round((a / b - 1) * 100, 2) if a and b else None


def fetch_one(sym: str, timeout: int = 15) -> dict | None:
    url = URL.format(sym=urllib.parse.quote(sym, safe=""))
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    res = (data.get("chart") or {}).get("result") or []
    if not res:
        return None
    res = res[0]
    closes = [c for c in ((res.get("indicators") or {}).get("quote") or [{}])[0].get("close") or [] if c]
    if len(closes) < 2:
        return None
    meta = res.get("meta") or {}
    last = meta.get("regularMarketPrice") or closes[-1]
    prev = closes[-2] if abs(closes[-1] - last) < 1e-9 else closes[-1]
    t = meta.get("regularMarketTime")
    return {
        "price": round(last, 4),
        "d1": _pct(last, prev),                                   # 하루 등락률 %
        "d5": _pct(last, closes[-6]) if len(closes) >= 6 else None,   # 1주(5거래일)
        "m1": _pct(last, closes[-22]) if len(closes) >= 22 else None,  # 1달(21거래일)
        "spark": [round(c, 4) for c in closes[-22:]],             # 작은 선 그래프용
        "at": datetime.fromtimestamp(t, timezone.utc).astimezone(ZoneInfo("Asia/Seoul")).isoformat(timespec="minutes") if t else "",
    }


def fetch_snapshot(cfg: dict, log=print) -> dict:
    """config 의 market.groups 에 적힌 종목을 한꺼번에 가져옵니다."""
    groups = cfg.get("groups") or []
    syms = [(g["id"], x) for g in groups for x in g.get("items", [])]

    def get(pair):
        gid, x = pair
        try:
            return gid, x, fetch_one(x["symbol"])
        except Exception as e:  # 한 종목 실패는 건너뜀
            log(f"   (시세 {x['symbol']} 건너뜀: {type(e).__name__})")
            return gid, x, None

    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(get, syms))
    out = {"fetched_at": datetime.now(ZoneInfo("Asia/Seoul")).isoformat(timespec="minutes"), "groups": []}
    for g in groups:
        rows = []
        for gid, x, q in results:
            if gid == g["id"] and q:
                rows.append({"name": x["name"], "symbol": x["symbol"], "unit": x.get("unit", ""), **q})
        out["groups"].append({"id": g["id"], "name": g["name"], "items": rows})
    n = sum(len(g["items"]) for g in out["groups"])
    log(f"📈 시세 {n}/{len(syms)}개 가져옴")
    return out


def has_data(snap: dict | None) -> bool:
    return bool(snap and any(g["items"] for g in snap.get("groups", [])))


def _num(v: float) -> str:
    return f"{v:,.2f}" if v < 1000 else f"{v:,.0f}"


def _sg(v) -> str:
    return "?" if v is None else f"{v:+.1f}%"


def prompt_block(snap: dict | None) -> str:
    """AI에게 줄 짧은 숫자 요약 (종목당 한 줄, 약 600자)."""
    if not has_data(snap):
        return ""
    lines = ["===== 참고: 시장 전체 흐름 (전 거래일 종가 기준, 하루/1주/1달 등락) ====="]
    for g in snap["groups"]:
        if g["items"]:
            lines.append(f"[{g['name']}] " + " · ".join(
                f"{x['name']} {_num(x['price'])} ({_sg(x['d1'])}/{_sg(x['d5'])}/{_sg(x['m1'])})" for x in g["items"]))
    return "\n".join(lines) + "\n"


def load(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save(path: Path, snap: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")

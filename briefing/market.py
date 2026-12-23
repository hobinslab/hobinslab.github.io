"""주식시장 전체 흐름: 지수·환율·금리·원자재·업종 ETF 시세를 무료로 가져옵니다 (AI 안 씀, 토큰 0).

- 데이터: Yahoo Finance 공개 차트 주소 (키 필요 없음). 종목 목록은 config.yaml 의 market: 에서 고칩니다.
- 결과는 docs/data/market.json 에 저장되고, 주식시장 탭(docs/market.html)에 그려집니다.
- AI 요약에는 숫자 몇 줄(약 1,000자)만 같이 보내서 '전체 흐름' 해석을 받습니다.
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

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?{query}"
UA = {"User-Agent": "Mozilla/5.0 (compatible; news-briefing/1.0)"}


def _pct(a: float, b: float) -> float | None:
    return round((a / b - 1) * 100, 2) if a and b else None


def _chart(sym: str, query: str, timeout: int) -> dict | None:
    url = URL.format(sym=urllib.parse.quote(sym, safe=""), query=query)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    res = (data.get("chart") or {}).get("result") or []
    return res[0] if res else None


def _day(ts: int, offset: int):
    """그 시장 현지 날짜."""
    return datetime.fromtimestamp(ts + offset, timezone.utc).date()


def _missing_prev_close(sym: str, known: list[float], timeout: int) -> float | None:
    """직전 거래일 종가가 비어 있을 때(야후가 하루쯤 늦게 채움) 하루짜리 차트에 적힌 '전일 종가'로 대신합니다.
    가끔 더 오래된 날의 종가가 적혀 있어서, 이미 아는 종가와 같으면 믿지 않습니다 (등락률 '-' 표시)."""
    try:
        v = ((_chart(sym, "range=1d&interval=1d", timeout) or {}).get("meta") or {}).get("chartPreviousClose")
    except Exception:
        return None
    if not v or any(abs(v - c) <= abs(c) * 1e-6 for c in known):
        return None
    return v


def fetch_one(sym: str, timeout: int = 15) -> dict | None:
    res = _chart(sym, "range=3mo&interval=1d", timeout)
    if not res:
        return None
    meta = res.get("meta") or {}
    offset = meta.get("gmtoffset") or 0
    closes = ((res.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    bars = [(_day(ts, offset), c or None) for ts, c in zip(res.get("timestamp") or [], closes)]
    if not bars:
        return None
    t = meta.get("regularMarketTime")
    last = meta.get("regularMarketPrice")
    if not last:  # 현재가가 없으면 마지막 종가를 현재가로
        while bars and not bars[-1][1]:
            bars.pop()
        if not bars:
            return None
        last, t = bars[-1][1], None
    # 맨 끝 칸이 현재가와 같은 날이면 '오늘' 칸이라 비교 대상에서 뺍니다.
    # (값이 같은지로 판단하면 소수점 오차 때문에 오늘을 오늘과 비교해 0.00% 가 나옴)
    if t is None or bars[-1][0] >= _day(t, offset):
        bars.pop()
    past = [c for _, c in bars]   # 지난 거래일 종가들. 빠진 날은 None 으로 자리를 남겨 날짜가 밀리지 않게 함
    known = [c for c in past if c]
    if not known:
        return None
    if past[-1] is None:
        past[-1] = _missing_prev_close(sym, known, timeout)

    def change(days: int) -> float | None:
        return _pct(last, past[-days]) if len(past) >= days else None

    return {
        "price": round(last, 4),
        "d1": change(1),       # 하루 등락률 % (직전 거래일 종가를 모르면 None)
        "d5": change(5),       # 1주(5거래일)
        "m1": change(21),      # 1달(21거래일)
        "spark": [round(c, 4) for c in [c for c in past if c][-21:] + [last]],   # 작은 선 그래프용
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
    """AI에게 줄 짧은 숫자 요약 (종목당 한 줄, 약 1,000자)."""
    if not has_data(snap):
        return ""
    lines = ["===== 참고: 시장 전체 흐름 (전 거래일 종가 기준, 하루/1주 등락) ====="]
    for g in snap["groups"]:
        if g["items"]:
            lines.append(f"[{g['name']}] " + " · ".join(
                f"{x['name']} {_num(x['price'])} ({_sg(x['d1'])}/{_sg(x['d5'])})" for x in g["items"]))
    return "\n".join(lines) + "\n"


def load(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save(path: Path, snap: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")

"""주식시장 전체 흐름: 지수·환율·금리·원자재·업종 ETF 시세를 무료로 가져옵니다 (AI 안 씀, 토큰 0).

- 데이터: Yahoo Finance 공개 차트 주소 (키 필요 없음). 종목 목록은 config.yaml 의 market: 에서 고칩니다.
- 결과는 docs/data/market.json 에 저장되고, 주식시장 탭(docs/market.html)에 그려집니다.
- AI 요약에는 숫자 몇 줄(약 1,000자)만 같이 보내서 '전체 흐름' 해석을 받습니다.
- 야후가 어제 종가를 늦게 채우는 날이 있어서, 확정된 종가를 market.json 의 closes 에 직접 모아 두고 빈칸을 채웁니다.
- 직전에 열렸어야 할 날에 거래가 없었으면 closed(휴장)로 표시합니다. 휴일 달력 없이 마지막 거래 시각으로 판단합니다.
- 가져오기가 실패한 종목은 지난 값을 날짜와 함께 그대로 두고, 전부 실패해도 아침 브리핑은 그대로 진행됩니다.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?{query}"
UA = {"User-Agent": "Mozilla/5.0 (compatible; news-briefing/1.0)"}
KST = ZoneInfo("Asia/Seoul")
KEEP_DAYS = 25           # 모아 둘 종가 수 (1달 등락률 = 21거래일 + 여유)
SETTLED_SEC = 2 * 3600   # 이 시간 넘게 시세가 안 바뀌었으면 장이 끝난 것으로 봄 (도쿄 점심 휴장 1시간보다 길게)
OPEN_GRACE_SEC = 30 * 60  # 개장 직후에는 시세가 늦게 들어와서 이만큼은 기다려 줌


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


def _settled(t: int, now: int, period: dict, offset: int) -> bool:
    """마지막 시세가 장중 값이 아니라 그날의 확정 종가인지."""
    end = period.get("end")
    ended = bool(end) and now >= end and _day(end, offset) == _day(t, offset)
    return ended or now - t >= SETTLED_SEC


def _expected_day(now: int, period: dict, offset: int):
    """쉬는 날이 없다면 지금 보여야 할 거래일. 오늘 장이 열린 뒤면 오늘, 아직이면 어제."""
    start = period.get("start")
    open_sec = (start + offset) % 86400 if start else 9 * 3600 + 1800
    passed = (now + offset) % 86400 >= open_sec + OPEN_GRACE_SEC
    return _day(now, offset) - timedelta(days=0 if passed else 1)


def _saved_closes(prev: dict, offset: int) -> dict[str, float]:
    """지난번 market.json 에 모아 둔 {날짜: 종가}. closes 가 없던 예전 파일이면 그때 가격이 확정 종가일 때만 씁니다."""
    if "closes" in prev:
        return dict(prev["closes"])
    try:
        t = int(datetime.fromisoformat(prev["at"]).timestamp())
        seen = int(datetime.fromisoformat(prev["fetched_at"]).timestamp())
    except (KeyError, ValueError):
        return {}
    return {_day(t, offset).isoformat(): prev["price"]} if _settled(t, seen, {}, offset) else {}


def _merge_closes(bars: dict[str, float | None], saved: dict[str, float], off: list[str]) -> dict[str, float | None]:
    """야후 종가의 빈칸과 빠진 날을 모아 둔 종가로 채웁니다. 한 번 확정해 저장한 종가는 바꾸지 않습니다."""
    if any(bars.get(d) and abs(bars[d] / c - 1) > 0.01 for d, c in saved.items()):
        saved = {}   # 액면분할 등으로 과거 값이 통째로 바뀐 종목: 옛 종가와 섞으면 등락률이 엉뚱해짐
    first = min(bars)
    out = {d: c for d, c in bars.items() if c or d not in off}   # 휴장일의 빈칸은 거래일로 세지 않음
    out.update({d: c for d, c in saved.items() if d >= first})
    return dict(sorted(out.items()))


def fetch_one(sym: str, timeout: int = 15, prev: dict | None = None, now: int | None = None) -> dict | None:
    """prev: 지난번에 저장한 같은 종목 (모아 둔 종가를 이어받음)."""
    res = _chart(sym, "range=3mo&interval=1d", timeout)
    if not res:
        return None
    prev, now = prev or {}, now or int(time.time())
    meta = res.get("meta") or {}
    offset = meta.get("gmtoffset") or 0
    period = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
    closes = ((res.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    bars = {_day(ts, offset).isoformat(): c or None for ts, c in zip(res.get("timestamp") or [], closes)}
    if not bars:
        return None
    t = meta.get("regularMarketTime")
    last = meta.get("regularMarketPrice")
    if last and t:
        last_day = _day(t, offset).isoformat()
    else:  # 현재가가 없으면 마지막 종가를 현재가로
        filled = [d for d, c in bars.items() if c]
        if not filled:
            return None
        last_day = max(filled)
        last, t = bars[last_day], None
    # 휴장 확인: 열렸어야 할 날보다 마지막 거래일이 앞이면 쉰 것 (24시간 도는 코인은 제외)
    off = list(prev.get("off") or [])
    expected = _expected_day(now, period, offset).isoformat()
    closed = bool(t) and meta.get("instrumentType") != "CRYPTOCURRENCY" and last_day < expected
    if closed and expected not in off:
        off = (off + [expected])[-KEEP_DAYS:]
    # 현재가와 같은 날(과 그 뒤 빈칸)은 '오늘' 칸이라 비교 대상에서 뺍니다.
    # (값이 같은지로 판단하면 소수점 오차 때문에 오늘을 오늘과 비교해 0.00% 가 나옴)
    merged = _merge_closes(bars, _saved_closes(prev, offset), off)
    history = {d: c for d, c in merged.items() if d < last_day}
    past = list(history.values())   # 지난 거래일 종가들. 모르는 날은 None 으로 자리를 남겨 날짜가 밀리지 않게 함
    known = [c for c in past if c]
    if not known:
        return None
    if past[-1] is None:
        past[-1] = _missing_prev_close(sym, known, timeout)

    def change(days: int) -> float | None:
        return _pct(last, past[-days]) if len(past) >= days else None

    if last_day < prev.get("day", ""):   # 지난번보다 옛 거래일 시세가 오면 바꾸지 않음
        return None
    keep = {d: round(c, 4) for d, c in history.items() if c}
    # 선물·환율·코인은 마지막 체결가가 그날 종가(정산가)와 달라서, 야후 종가가 나온 뒤에만 저장
    if t and meta.get("instrumentType") in ("INDEX", "ETF", "EQUITY") and _settled(t, now, period, offset):
        keep[last_day] = round(last, 4)
    return {
        "price": round(last, 4),
        "d1": change(1),       # 하루 등락률 % (직전 거래일 종가를 모르면 None)
        "d5": change(5),       # 1주(5거래일)
        "m1": change(21),      # 1달(21거래일)
        "spark": [round(c, 4) for c in [c for c in past if c][-21:] + [last]],   # 작은 선 그래프용
        "at": datetime.fromtimestamp(t, timezone.utc).astimezone(KST).isoformat(timespec="minutes") if t else "",
        "day": last_day,       # 이 가격의 거래일 (현지 날짜)
        "closed": closed,      # 직전에 열렸어야 할 날에 쉬었는지
        "closes": dict(list(keep.items())[-KEEP_DAYS:]),   # 다음번에 빈칸을 채울 확정 종가
        "off": off,            # 쉰 것으로 확인된 날
    }


def fetch_snapshot(cfg: dict, log=print, prev: dict | None = None) -> dict:
    """config 의 market.groups 에 적힌 종목을 한꺼번에 가져옵니다. prev = 지난번 market.json."""
    before = {x["symbol"]: {"fetched_at": (prev or {}).get("fetched_at", ""), **x}
              for g in (prev or {}).get("groups", []) for x in g.get("items", [])}
    groups = cfg.get("groups") or []
    syms = [(g["id"], x) for g in groups for x in g.get("items", [])]

    def get(pair):
        gid, x = pair
        try:
            return gid, x, fetch_one(x["symbol"], prev=before.get(x["symbol"]))
        except Exception as e:  # 한 종목 실패는 건너뜀
            log(f"   (시세 {x['symbol']} 건너뜀: {type(e).__name__})")
            return gid, x, None

    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(get, syms))
    fresh = sum(1 for *_, q in results if q)
    out = {"fetched_at": datetime.now(KST).isoformat(timespec="minutes"), "groups": []}
    for g in groups:
        rows = []
        for gid, x, q in results:
            old = before.get(x["symbol"])
            if gid == g["id"] and not q and old and fresh:   # 이 종목만 실패: 비우지 않고 지난 값을 날짜와 함께 유지
                rows.append({**{k: v for k, v in old.items() if k != "fetched_at"}, "name": x["name"],
                             "closed": False, "stale": True})
            if gid == g["id"] and q:
                rows.append({"name": x["name"], "symbol": x["symbol"], "unit": x.get("unit", ""), **q})
        out["groups"].append({"id": g["id"], "name": g["name"], "items": rows})
    log(f"📈 시세 {fresh}/{len(syms)}개 가져옴")
    return out


def has_data(snap: dict | None) -> bool:
    return bool(snap and any(g["items"] for g in snap.get("groups", [])))


def _num(v: float) -> str:
    return f"{v:,.2f}" if v < 1000 else f"{v:,.0f}"


def _sg(v) -> str:
    return "?" if v is None else f"{v:+.1f}%"


def day_label(x: dict) -> str:
    """쉰 시장은 '휴장 · 12/24 종가', 새로 못 가져온 종목은 '12/24 시세'. 평소에는 빈 문자열."""
    if not (x.get("closed") or x.get("stale")):
        return ""
    day = x.get("day") or x.get("at", "")[:10]
    md = f"{int(day[5:7])}/{int(day[8:10])}" if day else "지난"
    return f"{md} 시세" if x.get("stale") else f"휴장 · {md} 종가"


def prompt_block(snap: dict | None) -> str:
    """AI에게 줄 짧은 숫자 요약 (종목당 한 줄, 약 1,000자)."""
    if not has_data(snap):
        return ""
    lines = ["===== 참고: 시장 전체 흐름 (전 거래일 종가 기준, 하루/1주 등락) ====="]
    for g in snap["groups"]:
        if g["items"]:
            lines.append(f"[{g['name']}] " + " · ".join(
                f"{x['name']} {_num(x['price'])} ({_sg(x['d1'])}/{_sg(x['d5'])}"
                f"{', ' + day_label(x) if day_label(x) else ''})" for x in g["items"]))
    return "\n".join(lines) + "\n"


def load(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save(path: Path, snap: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")

"""주식시장 탭 화면 (docs/market.html): 시세 숫자 카드 + AI 흐름 해석 + 강세/약세 예상 + 증시 영향."""

from __future__ import annotations

from html import escape

from . import market as mk
from . import seo
from .models import Briefing
from .render import _byline, _market_html, app_head
from .styles import CSS, FONTS


def _spark(vals: list[float]) -> str:
    """최근 1달 흐름 선. 하루 등락과 방향이 다를 수 있어서 색으로 오름·내림을 나타내지 않습니다 (회색)."""
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1
    pts = " ".join(f"{i * 64 / (len(vals) - 1):.1f},{22 - (v - lo) / rng * 20 - 1:.1f}" for i, v in enumerate(vals))
    return (f'<svg width="64" height="22" viewBox="0 0 64 22" aria-hidden="true">'
            f'<polyline points="{pts}" fill="none" stroke="var(--muted)" stroke-width="1.6" stroke-linejoin="round"/></svg>')


def _pct_html(v) -> str:
    if v is None:
        return '<small class="flat">-</small>'
    cls = "up" if v > 0.05 else "down" if v < -0.05 else "flat"
    arrow = "▲" if cls == "up" else "▼" if cls == "down" else ""
    return f'<small class="{cls}">{arrow}{abs(v):.2f}%</small>'


def _sg(v) -> str:
    return "-" if v is None else f"{v:+.1f}%"


def _quote_row(x: dict) -> str:
    p = x["price"]
    price = f"{p:,.2f}" if p < 1000 else f"{p:,.0f}"
    spark = x.get("spark") or []
    off = mk.day_label(x)
    badge = f'<span class="off">{escape(off)}</span>' if off else ""
    return (f'<div class="qrow"><div><span class="nm">{escape(x["name"])}</span>{badge}'
            f'<span class="sub">1주 {_sg(x.get("d5"))} · 1달 {_sg(x.get("m1"))}</span></div>'
            f'<div class="px">{price}{_pct_html(x.get("d1"))}</div>{_spark(spark)}</div>')


def _picks_html(briefing: Briefing) -> str:
    """증시 영향 항목의 '관련 종목'을 방향별로 모아 보여 줍니다 (추가 AI 호출 없음)."""
    ups = [m for m in briefing.market_items if m.direction == "상승 요인" and m.tickers]
    downs = [m for m in briefing.market_items if m.direction == "하락 요인" and m.tickers]
    if not (ups or downs):
        return ""

    def lis(ms):
        return "".join(f'<li>{escape(m.tickers)}<span>{escape(m.horizon or "")}{" · " if m.horizon and m.risk else ""}'
                       f'{("리스크: " + escape(m.risk)) if m.risk else ""}</span></li>' for m in ms) or "<li><span>오늘은 없음</span></li>"
    return (f'<section class="card"><h2 class="sec">AI가 보는 오늘의 종목 <small>예측</small></h2>'
            f'<div class="picks"><div><h3>▲ 강세 예상</h3><ul>{lis(ups)}</ul></div>'
            f'<div class="d"><h3>▼ 약세 예상</h3><ul>{lis(downs)}</ul></div></div>'
            '<p class="disclaimer">오늘 뉴스를 바탕으로 AI가 고른 관심 종목일 뿐, 매수·매도 추천이 아닙니다. 투자 판단과 책임은 본인에게 있습니다.</p></section>')


def build_market_page(date_label: str, briefing: Briefing, snap: dict | None) -> str:
    cards = []
    if mk.has_data(snap):
        idx = next((g for g in snap["groups"] if g["id"] == "index"), None)
        if idx and idx["items"]:
            closed = [x for x in idx["items"] if x.get("closed")]
            # 쉬었거나 새로 못 가져온 지수는 오름·내림에서 빼고 따로 셈. 주말처럼 모두 쉬었으면 직전 거래일 결과를 그대로 보여 줌
            live = [x for x in idx["items"] if not (x.get("closed") or x.get("stale"))] or idx["items"]
            n_up = sum(1 for x in live if (x.get("d1") or 0) > 0.05)
            n_dn = sum(1 for x in live if (x.get("d1") or 0) < -0.05)
            n_fl = sum(1 for x in live if x.get("d1") is not None) - n_up - n_dn   # 등락률을 모르는 지수는 안 셈
            mood = "오르는 쪽" if n_up > n_dn else "내리는 쪽" if n_dn > n_up else "엇갈림"
            if len(closed) == len(idx["items"]):
                mood = "휴장 · 직전 거래일 기준"
            offs = f'<p class="offnote">휴장: {escape(", ".join(x["name"] for x in closed))}</p>' if closed else ""
            flow = f'<p class="flow">📈 {escape(briefing.market_flow)}</p>' if briefing.market_flow else ""
            cards.append(f'<section id="flow" class="market card"><h2 class="sec">시장 전체 흐름 <small>{mood}</small></h2>'
                         f'<div class="mstats"><div class="u"><strong>{n_up}</strong><span>오른 지수</span></div>'
                         f'<div class="d"><strong>{n_dn}</strong><span>내린 지수</span></div>'
                         f'<div><strong>{n_fl}</strong><span>보합</span></div></div>{offs}{flow}</section>')
        for g in snap["groups"]:
            if g["items"]:
                cards.append(f'<section id="g-{escape(g["id"])}" class="card"><h2 class="sec">{escape(g["name"])}'
                             f'<small>전일 대비</small></h2>{"".join(_quote_row(x) for x in g["items"])}</section>')
        at = snap.get("fetched_at", "")
        when = f"{at[5:7]}/{at[8:10]} {at[11:16]} 기준 시세" if len(at) >= 16 else ""
    else:
        cards.append('<p class="notice">오늘은 시세를 가져오지 못했어요. 내일 아침에 다시 시도합니다.</p>')
        when = ""
    picks = _picks_html(briefing)
    market = _market_html(briefing)
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>주식시장 · 글로벌 팩트 브리핑</title>
{seo.head_tags("주식시장 한눈에 · 글로벌 팩트 브리핑", "market.html",
               "지수·환율·금리·업종 흐름과 오늘 뉴스가 증시에 줄 영향을 매일 아침 정리합니다.")}
<style>{CSS}</style>{FONTS}{app_head("")}</head>
<body><div class="wrap">
<header class="hero card">
<div class="topline"><span class="brand"><b>F</b>팩트브리핑</span><a class="pillbtn" href="./">오늘 브리핑</a></div>
<div class="date">{escape(date_label)}</div>
<h1>주식시장<br>한눈에</h1>
<div class="meta">{f'<span class="chip">{escape(when)}</span>' if when else ""}{_byline(briefing)}</div>
</header>
{''.join(cards)}
{picks}
{market}
<footer>시세는 전 거래일 종가 기준이며 늦게 반영될 수 있습니다. 모든 분석은 뉴스를 바탕으로 한 AI의 일반적인 의견이며 투자 권유가 아닙니다.</footer>
</div></body></html>"""

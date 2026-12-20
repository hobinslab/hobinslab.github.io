"""쿠팡 파트너스: 브리핑 페이지 맨 아래 footer 끝에 작은 글씨 한 줄만 붙임 (뉴스·속보 화면은 그대로)."""
from __future__ import annotations

from html import escape

# 파트너스 가입 후 받은 내 링크. 비어 있으면 고지 문구만 표시.
COUPANG_URL = "https://link.coupang.com/a/jCImQ8303w"  # 골드박스(오늘의 특가), 파트너스 ID AF2541866
COUPANG_NOTE = "이 사이트는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."


def ad_note_html() -> str:
    link = ""
    if COUPANG_URL.startswith("https://"):
        link = (f'<a href="{escape(COUPANG_URL)}" target="_blank" rel="sponsored noopener" '
                'style="color:inherit">쿠팡 둘러보기</a> · ')
    return (f'<div class="ad-note" style="margin-top:6px;font-size:11px;opacity:.7">'
            f'{link}{escape(COUPANG_NOTE)}</div>')


def ad_card_html() -> str:
    """뉴스가 다 끝난 뒤, footer 바로 위에 붙는 작은 쿠팡 카드. 링크가 없으면 흐린 "광고 자리" 표시."""
    style = ('display:flex;align-items:center;justify-content:space-between;gap:10px;text-decoration:none;'
             'padding:14px 18px')
    if not COUPANG_URL.startswith("https://"):  # 링크 받기 전: 자리만 보이게
        return (f'<div class="card ad-card" style="{style};opacity:.6">'
                '<span style="font-size:14px;font-weight:700">🛒 광고 자리 (쿠팡 준비 중)</span>'
                '<span style="font-size:11px;color:var(--muted);font-weight:600">광고</span></div>')
    return (f'<a class="card ad-card" href="{escape(COUPANG_URL)}" target="_blank" rel="sponsored noopener" '
            f'style="{style}">'
            '<span style="font-size:14px;font-weight:700">🛒 오늘의 쿠팡 특가 둘러보기</span>'
            '<span style="font-size:11px;color:var(--muted);font-weight:600">광고</span></a>')

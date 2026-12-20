"""쿠팡 파트너스: 브리핑 페이지 맨 아래 footer 끝에 작은 글씨 한 줄만 붙임 (뉴스·속보 화면은 그대로)."""
from __future__ import annotations

from html import escape

# 파트너스 가입 후 받은 내 링크. 비어 있으면 고지 문구만 표시.
COUPANG_URL = ""
COUPANG_NOTE = "이 사이트는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."


def ad_note_html() -> str:
    link = ""
    if COUPANG_URL.startswith("https://"):
        link = (f'<a href="{escape(COUPANG_URL)}" target="_blank" rel="sponsored noopener" '
                'style="color:inherit">쿠팡 둘러보기</a> · ')
    return (f'<div class="ad-note" style="margin-top:6px;font-size:11px;opacity:.7">'
            f'{link}{escape(COUPANG_NOTE)}</div>')

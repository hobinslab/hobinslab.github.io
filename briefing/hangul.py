"""한자를 한글로 바꿉니다 (AI 호출 없음, 토큰 0).

AI에게 "한자를 쓰지 말라"고 시키지만(prompts.py), 신문 제목의 美·與·審 같은 글자를 그대로 옮길 때가 있어서
화면에 올리기 전에 프로그램이 한 번 더 바꿉니다.

- 혼자 쓰인 줄임 글자는 뜻으로: 美 상원 → 미국 상원, 與 '철회론' → 여당 '철회론'
- 나머지는 소리대로: 탄핵審 → 탄핵심, 美中 → 미중
- 괄호로 덧붙인 한자는 지움: 반(反)세계화 → 반세계화
- 번역 안 된 일본어 원문(한글이 하나도 없는 글)은 건드리지 않음
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

HAN = "\u3005\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
KANA = "\u3041-\u3096\u30a1-\u30fa\u30fc"
_HAS_HAN = re.compile(f"[{HAN}]")
_HAS_HANGUL = re.compile("[가-힣]")

# 혼자 쓰인 한 글자 → 뜻이 통하는 말
WORDS = {
    "美": "미국", "日": "일본", "中": "중국", "韓": "한국", "北": "북한", "南": "남한", "英": "영국", "獨": "독일",
    "佛": "프랑스", "露": "러시아", "伊": "이탈리아", "印": "인도", "濠": "호주", "臺": "대만", "台": "대만", "越": "베트남",
    "與": "여당", "野": "야당", "檢": "검찰", "警": "경찰", "靑": "청와대", "青": "청와대", "軍": "군", "法": "법원",
    "男": "남성", "女": "여성", "前": "전", "現": "현", "故": "고", "新": "신", "株": "주식",
}
# 성씨 (뒤에 직함이 붙거나 혼자 쓰일 때): 李대통령 → 이 대통령
SURNAMES = {"李": "이", "尹": "윤", "文": "문", "朴": "박", "金": "김", "曺": "조", "曹": "조", "趙": "조", "韓": "한",
            "崔": "최", "鄭": "정", "張": "장", "安": "안", "宋": "송", "吳": "오", "洪": "홍", "盧": "노", "習": "시진핑"}
TITLES = "대통령|대표|총리|장관|의원|후보|정부|시장|지사|회장|사장|부회장|원내대표|위원장|주석|전 대통령|前"
PARTICLES = "은|는|이|가|을|를|과|와|의|에|에서|에게|도|만|로|으로|서|엔|에선|까지|부터"

# 화면에 나오는 일본 언론사 이름 (목록에 없는 곳은 한자 소리대로)
OUTLETS = {
    "読売新聞": "요미우리신문", "読売新聞オンライン": "요미우리신문", "日本経済新聞": "니혼게이자이신문", "毎日新聞": "마이니치신문",
    "産経ニュース": "산케이뉴스", "産経新聞": "산케이신문", "時事ドットコム": "지지통신", "時事通信": "지지통신",
    "テレ朝NEWS": "TV아사히 뉴스", "朝日新聞": "아사히신문", "やさしい朝日新聞": "쉬운 아사히신문", "西日本新聞me": "니시닛폰신문",
    "日テレNEWS NNN": "닛테레 뉴스", "沖縄タイムス社": "오키나와타임스", "琉球新報": "류큐신보", "東京新聞": "도쿄신문",
    "株探": "가부탄", "下野新聞社": "시모쓰케신문", "信濃毎日新聞デジタル": "시나노마이니치신문", "東洋経済オンライン": "도요게이자이",
    "北海道新聞デジタル": "홋카이도신문", "新潟日報": "니가타일보", "中日新聞Web": "주니치신문", "みんかぶ FX/為替": "민카부 FX/외환",
    "南日本新聞": "미나미닛폰신문", "財経新聞": "자이케이신문", "千葉日報オンライン": "지바일보", "東奥日報社": "도오일보",
    "KBC九州朝日放送": "KBC 규슈아사히방송", "LuckyFM茨城放送": "LuckyFM 이바라키방송", "野村證券": "노무라증권",
    "四季報オンライン": "시키호 온라인", "北日本新聞webunプラス": "기타닛폰신문", "福岡TNCニュース": "후쿠오카 TNC 뉴스",
    "日刊スポーツ": "닛칸스포츠", "中日BIZナビ": "주니치 BIZ 내비", "日経クロステック": "닛케이 크로스테크", "山陽新聞": "산요신문",
    "上毛新聞電子版": "조모신문", "NEXCO 東日本": "NEXCO 히가시니혼", "佐賀新聞": "사가신문", "北國新聞": "홋코쿠신문",
    "日本共産党": "일본공산당", "第一ライフ資産運用経済研究所": "다이이치라이프 경제연구소", "ニューズウィーク日本版": "뉴스위크 일본판",
    "HTB 北海道テレビ": "HTB 홋카이도TV", "神戸新聞": "고베신문", "シブヤ経済新聞": "시부야경제신문", "共同通信": "교도통신",
    "ロイター": "로이터", "ブルームバーグ": "블룸버그", "河北新報": "가호쿠신보", "京都新聞": "교토신문", "中国新聞": "주고쿠신문",
}


@lru_cache(maxsize=1)
def _sounds() -> dict[str, str]:
    table = {}
    for line in (Path(__file__).parent / "hanja_table.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            sound, chars = line.split(" ", 1)
            table.update(dict.fromkeys(chars, sound))
    return table


def _split(ch: str) -> tuple[int, int, int]:
    n = ord(ch) - 0xAC00
    return n // 588, n % 588 // 28, n % 28


def _word_start(ch: str) -> str:
    """두음법칙: 단어 첫머리의 리→이, 녀→여, 로→노."""
    cho, jung, jong = _split(ch)
    y_sound = jung in (2, 3, 6, 7, 12, 17, 20)   # ㅑㅒㅕㅖㅛㅠㅣ
    if cho == 5:
        cho = 11 if y_sound else 2
    elif cho == 2 and y_sound:
        cho = 11
    return chr(0xAC00 + cho * 588 + jung * 28 + jong)


def _read(run: str, before: str) -> str:
    """한자 덩어리를 소리대로. before = 바로 앞 글자."""
    import unicodedata
    out = ""
    for ch in unicodedata.normalize("NFKC", run):
        if ch == "々":
            out += out[-1:]
            continue
        s = _sounds().get(ch)
        if not s:   # 표에 없는 아주 드문 글자는 뺌 (화면에 한자를 남기지 않게)
            continue
        prev = out[-1:] or before
        if not out and not re.match(r"[가-힣0-9]", before):
            s = _word_start(s)
        elif s in "률렬" and re.match("[가-힣]", prev) and _split(prev)[2] in (0, 4):   # 받침 없음·ㄴ 뒤: 비율, 선율
            s = {"률": "율", "렬": "열"}[s]
        out += s
    return out


def _fix_particle(word: str, p: str) -> str:
    """바뀐 말의 받침에 맞게 조사 고치기: 美가 → 미국이."""
    jong = _split(word[-1])[2]
    for closed, opened in (("은", "는"), ("이", "가"), ("을", "를"), ("과", "와")):
        if p in (closed, opened):
            return closed if jong else opened
    if p in ("로", "으로"):
        return "로" if jong in (0, 8) else "으로"
    if p in ("서", "엔", "에선"):
        return {"서": "에서"}.get(p, p)
    return p


_SINGLE = re.compile(f"(?<![{HAN}가-힣0-9A-Za-z])([{HAN}])(?![{HAN}{KANA}])(?:({PARTICLES})(?![가-힣]))?")
_PAREN = re.compile(f"(?<=[가-힣])\\s?[(（]([{HAN}{KANA}·\\s]+)[)）]")
_RUN = re.compile(f"[{HAN}]+")


def to_hangul(text: str) -> str:
    """한국어 글 속 한자를 한글로. 한글이 하나도 없는 글(일본어 원문 등)은 그대로 둡니다."""
    if not text or not _HAS_HAN.search(text) or not _HAS_HANGUL.search(text):
        return text
    import unicodedata
    text = _RUN.sub(lambda m: unicodedata.normalize("NFKC", m[0]), text)   # 모양만 같은 호환 글자 통일 (李 두 종류)

    def paren(m):
        inner = m[1].strip()
        # 두 글자 이상이거나 앞말과 소리가 같으면 앞말의 한자 표기 → 지움. 도요타(日) 같은 건 남겨서 아래에서 바꿈
        same = _read(inner, "가")[-1:] == text[m.start() - 1] or _read(inner, "")[-1:] == text[m.start() - 1]
        return "" if len(inner) >= 2 or same else m[0]

    def single(m):
        ch, p = m[1], m[2] or ""
        rest = text[m.end():]
        if ch in SURNAMES and re.match(f"\\s?({TITLES})", rest):
            word = SURNAMES[ch]
        else:
            word = WORDS.get(ch) or SURNAMES.get(ch)
        if not word:
            return m[0]
        if p:
            return word + _fix_particle(word, p)
        if re.match("[가-힣]", rest):
            if ch == "新" or rest[0] in "측한":   # 新정책 → 신정책, 北측 → 북측
                return _read(ch, "")
            return word + " "
        return word

    text = _PAREN.sub(paren, text)
    text = _SINGLE.sub(single, text)
    return _RUN.sub(lambda m: _read(m[0], text[m.start() - 1] if m.start() else ""), text)


_KANA = dict(zip("アイウエオカキクケコガギグゲゴサシスセソザジズゼゾタチツテトダヂヅデドナニヌネノハヒフヘホバビブベボパピプペポマミムメモヤユヨラリルレロワヲヴァィゥェォ",
                 "아이우에오카키쿠케코가기구게고사시스세소자지즈제조타치쓰테토다지즈데도나니누네노하히후헤호바비부베보파피푸페포마미무메모야유요라리루레로와오부아이우에오"))


def _kana(text: str) -> str:
    """일본 글자(가나)를 소리대로: ニュース → 뉴스."""
    out = ""
    for ch in text:
        ch = chr(ord(ch) + 0x60) if "ぁ" <= ch <= "ゖ" else ch   # 히라가나 → 가타카나
        last = _split(out[-1]) if out and "가" <= out[-1] <= "힣" else None
        if ch in "ャュョ" and last:
            out = out[:-1] + chr(0xAC00 + last[0] * 588 + {"ャ": 2, "ュ": 17, "ョ": 12}[ch] * 28)
        elif ch in "ンッ" and last and last[2] == 0:
            out = out[:-1] + chr(ord(out[-1]) + (4 if ch == "ン" else 19))
        else:
            out += _KANA.get(ch, "")   # 긴소리표(ー)는 뺌
    return out


def outlet(name: str) -> str:
    """언론사 이름을 한글로 (화면 표시용)."""
    if not name or name in OUTLETS:
        return OUTLETS.get(name, name)
    return re.sub(f"[{KANA}]+", lambda m: _kana(m[0]), _RUN.sub(lambda m: _read(m[0], ""), name))


def clean(obj):
    """AI 답변(JSON) 안의 모든 글을 한글로. 번호 같은 다른 값은 그대로."""
    if isinstance(obj, str):
        return to_hangul(obj)
    if isinstance(obj, list):
        return [clean(x) for x in obj]
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items()}
    return obj

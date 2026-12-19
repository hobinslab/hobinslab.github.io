"""서로 관련 없는 뉴스가 한 카드에 섞였는지 '프로그램으로' 점검합니다. (AI 호출 없음, 토큰 0)

방법
- 카드 하나의 근거 기사들(제목 + 소개문)에서 핵심 단어를 뽑습니다.
- 인물/기업 검색어(예: 그 사람 이름)는 모든 기사에 들어가니 비교에서 뺍니다.
- 기사끼리 겹치는 단어가 있으면 '같은 이야기'로 이어 줍니다.
- 끝까지 서로 안 이어지는 묶음이 생기면 '섞인 카드'로 봅니다.

오탐(같은 사건인데 갈라 버리는 것)을 줄이려고 조심스럽게 판단합니다.
- 언어(문자)가 다른 기사끼리는 단어 비교가 안 되니 '같은 이야기'로 간주합니다.
- 단어가 너무 적은 기사(제목만 짧게 있는 경우 등)도 판단하지 않습니다.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

STOP = set("""
the a an and or but of to in on at for from by with without as is are was were be been being has have had
its it this that these those after before over under into about amid against new says said say report reports
will would could can may might not no than then more most up down out off his her their our your they he she we
you who what when where why how all just only also into onto via per vs news live update updates today week
year years day days first last next one two three four five six seven eight nine ten
""".split())

LATIN = re.compile(r"[A-Za-z][A-Za-z'\-]+|\d+")
HANGUL = re.compile(r"[가-힣]{2,}")
CJK = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]{2,}")


def _script(text: str) -> str:
    h = len(re.findall(r"[가-힣]", text))
    j = len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]", text))
    l = len(re.findall(r"[A-Za-z]", text))
    return max((h, "ko"), (j, "ja"), (l, "en"))[1]


def _bigrams(word: str) -> set[str]:
    return {word[i:i + 2] for i in range(len(word) - 1)}


@lru_cache(maxsize=1)
def entity_words() -> frozenset[str]:
    """config.yaml 의 인물/기업 검색어 단어들 (모든 기사에 공통으로 들어가니 비교에서 뺌)."""
    try:
        import yaml
        cfg = yaml.safe_load((Path(__file__).parent.parent / "config.yaml").read_text(encoding="utf-8"))
        ents = (cfg.get("people_companies") or {}).get("entities") or []
        text = " ".join(f"{e.get('name', '')} {e.get('query', '')}" for e in ents)
    except Exception:
        return frozenset()
    words = {w.lower()[:5] for w in LATIN.findall(text)}
    for w in HANGUL.findall(text) + CJK.findall(text):
        words |= _bigrams(w)
    return frozenset(words)


def keywords(text: str) -> tuple[str, set[str]]:
    """(문자 종류, 핵심 단어 집합). 영어는 앞 5글자로 맞춰 welcome/welcoming 을 같게 봅니다."""
    ignore = entity_words()
    words = {w.lower()[:5] for w in LATIN.findall(text)
             if w.lower() not in STOP and (len(w) >= 3 or w.isdigit())}
    for w in HANGUL.findall(text) + CJK.findall(text):
        words |= _bigrams(w)
    return _script(text), words - ignore


def _related(a: tuple[str, set[str]], b: tuple[str, set[str]]) -> bool:
    (sa, wa), (sb, wb) = a, b
    if sa != sb or len(wa) < 3 or len(wb) < 3:
        return True  # 비교할 수 없으면 '같은 이야기'로 간주 (함부로 가르지 않음)
    shared = wa & wb
    if sa == "en":
        return len(shared) >= 1
    return len(shared) >= 2  # 한글·일본어는 두 글자 조각 2개 이상 겹치면 같은 이야기


def story_groups(texts: list[str]) -> list[list[int]]:
    """기사들을 '서로 이어지는 이야기' 묶음으로 나눕니다. 묶음이 2개 이상이면 섞인 카드입니다."""
    kws = [keywords(t) for t in texts]
    parent = list(range(len(texts)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            if _related(kws[i], kws[j]):
                parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(len(texts)):
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())

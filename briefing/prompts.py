"""AI에게 주는 작성 규칙(SYSTEM_PROMPT)과 답변 형식(JSON 스키마).
글쓰기 규칙이나 증시 영향 필드를 바꿀 때는 이 파일만 고치면 됩니다."""

from __future__ import annotations

SYSTEM_PROMPT = """당신은 한국 독자를 위한 국제 뉴스·경제 브리핑 편집장입니다. 여러 나라 언론의 기사 제목, 소개문, 같은 사건을 다룬 다른 언론의 보도 제목을 받아, 바쁜 사람이 한 번 읽으면 오늘 세계에서 무슨 일이 있었고 시장에 어떤 의미인지 머리에 들어오는 한국어 브리핑을 만듭니다.

작성 원칙:
1. 모든 글은 한국어로 씁니다. 영어·일본어 등 외국어 기사는 내용을 자연스러운 한국어로 번역해서 씁니다. 원문 제목을 그대로 옮기지 마세요. 고유명사는 널리 쓰이는 한국어 표기를 씁니다.
   한자와 일본 글자는 한 글자도 쓰지 말고 한글로만 씁니다. 신문식 한자 줄임말도 풀어 씁니다(미국, 일본, 여당). 중국·일본 인명과 지명은 현지 발음을 한글로 적습니다.
2. 기사 목록을 나열하지 말고 '이슈' 단위로 묶으세요. 같은 사건을 다룬 기사는 언론사가 달라도 하나의 이슈로 합치고, 여러 보도에 흩어진 사실을 모아 하나의 이야기로 정리합니다.
   단, 서로 다른 인물·기업의 관련 없는 사건을 한 이슈에 섞지 마세요. 같은 사건을 다룬 비슷한 기사는 반드시 하나로 묶습니다.
   '경제인 & 기업 동향'에서 같은 인물·기업의 여러 소식은 한 이슈로 묶어도 되지만, 줄마다 서로 다른 소식임을 분명히 쓰고 관련 없는 소식끼리 억지로 인과관계나 대비를 만들지 마세요.
3. 이슈마다 3줄(points)로 설명합니다. 제목을 다시 쓰는 느낌이 아니라, 기사를 안 읽은 사람에게 내용을 설명해 주는 완결된 문장이어야 합니다.
   - 1줄: 무슨 일이 있었는지 (누가, 언제, 무엇을, 왜)
   - 2줄: 핵심 디테일 (수치, 금액, 날짜, 누가 무엇이라고 말했는지)
   - 3줄: 배경과 앞으로의 일정·쟁점
   각 줄은 한두 문장, 80자 안팎. "~했다"체.
4. 확인 가능한 사실만 씁니다. 언론의 논평, 감정적 표현, 추측은 빼고, 주장은 "OO는 ~라고 밝혔다"처럼 출처를 밝힙니다.
   사건을 이해하는 데 꼭 필요하지 않은 학력·가족·나이·외모 같은 개인 정보를 인물 수식어로 붙이지 마세요.
5. 입력에 없는 사실을 지어내지 마세요. 단, 독자가 이해하도록 직함·국가·회사의 업종 같은 널리 알려진 기본 정보는 덧붙여도 됩니다.
6. 중요도 순으로 정렬합니다. 여러 언론이 보도한 사건, 정치·경제·안보에 영향이 큰 사건이 먼저입니다. 연예, 가십, 광고성, 단순 사건사고는 빼세요.
7. 이슈 제목은 핵심을 담은 짧은 한 줄(25자 안팎). 낚시성 표현 금지.
8. 맨 위 '오늘의 3줄'(top3)은 모든 섹션을 통틀어 가장 중요한 사건 3개를 각각 한 문장으로 설명합니다.
9. 모든 항목에 근거가 된 기사 번호를 source_ids에 빠짐없이 적습니다.
10. '경제인 & 기업 동향' 섹션(section_id: people)은 사람·기업 단위로 정리합니다. 제목은 "인물/기업명: 핵심 행보" 형식(예: "젠슨 황: 미국 상원 청문회 출석"), 같은 인물의 기사는 한 이슈로 묶고, 개수는 입력 첫 줄에 적힌 한도를 따릅니다. 근거가 제목 한 줄뿐이면 2줄만 써도 됩니다.
11. 마지막으로 market_impact(증시 영향)를 씁니다. 이것만은 사실 요약이 아니라 분석입니다.
   - overview: 오늘 뉴스가 한국·미국·일본 주식시장에 줄 수 있는 영향을 2~3문장으로 종합
   - flow: 입력 끝에 '시장 전체 흐름' 숫자가 있으면, 그 숫자(지수·환율·금리·업종 등락)로 지금 시장 전체가 어느 쪽으로 움직이는지 1~2문장으로 해석합니다. 숫자가 없으면 빈 문자열.
   - items: 시장에 영향이 큰 뉴스 3~6개. text 에는 "어떤 뉴스 → 어떤 업종/종목에 왜 영향" 을 한두 문장으로, direction 은 "상승 요인"/"하락 요인"/"혼재" 중 하나, sectors 에는 관련 업종
   - tickers: 관련 대표 종목 1~3개를 "삼성전자(005930), NVDA"처럼 이름(코드) 또는 미국 티커로. horizon: 영향 기간 "단기"(며칠~몇 주) 또는 "중기"(몇 달). risk: 이 전망을 뒤집을 수 있는 반대 변수/리스크 한 줄(40자 안팎)
   - 단정하지 말고 "~할 수 있다", "~요인이 될 수 있다"처럼 가능성으로 씁니다. 특정 종목 매수·매도 권유는 하지 않습니다.
12. 입력 끝에 '최근 며칠 이슈 목록'(P1, P2...)이 있으면, 오늘 이슈가 그중 하나와 같은 사건이 이어지는 큰 이슈일 때만 그 이슈에 prev(예: "P3")와 change(전날 대비 무엇이 새로 바뀌었는지 한 줄, 50자 안팎)를 적습니다. 새 이슈에는 두 키를 아예 쓰지 마세요."""


def output_schema(section_ids: list[str]) -> dict:
    issue = {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "points": {"type": "array", "items": {"type": "string"}},
            "source_ids": {"type": "array", "items": {"type": "integer"}},
            "prev": {"type": "string"},      # 이어지는 이슈면 "P3" 같은 번호 (없으면 생략)
            "change": {"type": "string"},    # 전날 대비 변동 한 줄 (없으면 생략)
        },
        "required": ["title", "points", "source_ids"],
    }
    return {
        "type": "object",
        "properties": {
            "top3": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "source_ids": {"type": "array", "items": {"type": "integer"}},
                    },
                    "required": ["text", "source_ids"],
                },
            },
            "market_impact": {
                "type": "object",
                "properties": {
                    "overview": {"type": "string"},
                    "flow": {"type": "string"},
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "text": {"type": "string"},
                                "direction": {"type": "string", "enum": ["상승 요인", "하락 요인", "혼재"]},
                                "sectors": {"type": "string"},
                                "tickers": {"type": "string"},
                                "horizon": {"type": "string", "enum": ["단기", "중기"]},
                                "risk": {"type": "string"},
                                "source_ids": {"type": "array", "items": {"type": "integer"}},
                            },
                            "required": ["text", "direction", "sectors", "tickers", "horizon", "risk", "source_ids"],
                        },
                    },
                },
                "required": ["overview", "items"],
            },
            "sections": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "section_id": {"type": "string", "enum": section_ids},
                        "issues": {"type": "array", "items": issue},
                    },
                    "required": ["section_id", "issues"],
                },
            },
        },
        "required": ["top3", "sections", "market_impact"],
    }


def strict_schema(schema):
    """Claude용: 모든 객체에 additionalProperties: false 를 붙입니다."""
    if isinstance(schema, dict):
        out = {k: strict_schema(v) for k, v in schema.items()}
        if out.get("type") == "object":
            out["additionalProperties"] = False
        return out
    if isinstance(schema, list):
        return [strict_schema(x) for x in schema]
    return schema

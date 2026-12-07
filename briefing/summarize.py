"""2단계: 모은 기사를 Claude(AI)에게 보내 한국어 팩트 요약을 받습니다.

비용과 정확성을 위한 장치
- 섹션(국가)마다 딱 1번만 AI를 부릅니다. (하루 총 호출 수 = 켜 둔 섹션 수)
- 기사 본문이 아니라 '제목 + 300자 소개문'만 보냅니다.
- AI에게 링크를 쓰게 하지 않습니다. 기사마다 [번호]를 붙여 보내고,
  AI는 "몇 번 기사를 근거로 썼는지"만 답합니다. 실제 링크는 프로그램이 붙이므로
  AI가 가짜 링크를 지어낼 수 없습니다.
- 답변 형식을 JSON 틀(schema)로 고정해서 항상 같은 모양으로 받습니다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from .collect import Article

SYSTEM_PROMPT = """당신은 국제 뉴스 팩트 브리핑 편집자입니다. 여러 나라 언론의 헤드라인과 짧은 소개문을 받아, 한국 독자를 위한 한국어 팩트 요약을 만듭니다.

원칙:
1. 확인 가능한 사실(누가, 무엇을, 언제, 어디서, 수치)만 씁니다. 기자나 언론사의 논평, 평가, 감정적 표현, 추측은 빼세요.
2. 정치적으로 기울어진 단어 대신 중립적인 표현을 씁니다. 주장은 "OO는 ~라고 밝혔다"처럼 누구의 주장인지 밝힙니다.
3. 같은 사건을 다룬 여러 기사는 하나의 항목으로 묶고, 공통으로 보도된 사실을 중심으로 씁니다. 출처끼리 내용이 다르면 그 차이를 짧게 적습니다.
4. 주어진 입력에 없는 내용은 절대 추가하지 마세요. 배경지식으로 빈칸을 채우지 않습니다.
5. 외국어 기사는 자연스러운 한국어로 옮깁니다. 고유명사는 널리 쓰이는 한국어 표기를 쓰세요.
6. 각 항목마다 근거가 된 기사 번호를 source_ids에 모두 적습니다.
7. 중요도(사회적 영향, 여러 언론의 보도 여부) 순으로 정렬합니다. 연예·가십·광고성 기사는 제외합니다."""

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "headline": {"type": "string"},
                    "summary": {"type": "string"},
                    "source_ids": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["headline", "summary", "source_ids"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["items"],
    "additionalProperties": False,
}


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0

    def cost_usd(self, llm_cfg: dict) -> float:
        return (self.input_tokens * llm_cfg["price_input_per_million"]
                + self.output_tokens * llm_cfg["price_output_per_million"]) / 1_000_000


@dataclass
class SummaryItem:
    headline: str
    summary: str
    links: list[dict] = field(default_factory=list)  # [{"name": 언론사, "url": 링크}]
    tag: str = ""

    @property
    def verified(self) -> bool:
        """서로 다른 언론사 2곳 이상이 보도했으면 '복수 출처'로 표시."""
        return len({l["name"] for l in self.links}) >= 2


def build_prompt(section_name: str, articles: list[Article], max_items: int) -> str:
    lines = [f"섹션: {section_name}", f"아래 기사들을 최대 {max_items}개 항목으로 요약하세요.", ""]
    for i, a in enumerate(articles, start=1):
        outlets = ", ".join(sorted({s.name for s in a.sources}))
        tag = f" [대상: {a.tag}]" if a.tag else ""
        lines.append(f"[{i}]{tag} ({a.source_count}개 출처: {outlets} | {a.published:%Y-%m-%d %H:%M} UTC)")
        lines.append(f"제목: {a.title}")
        if a.snippet:
            lines.append(f"소개: {a.snippet}")
        lines.append("")
    return "\n".join(lines)


def attach_links(source_ids: list[int], articles: list[Article]) -> tuple[list[dict], str]:
    """AI가 고른 기사 번호 → 실제 원문 링크로 바꿉니다. 없는 번호는 무시."""
    links, tags, seen = [], [], set()
    for sid in source_ids:
        if 1 <= sid <= len(articles):
            art = articles[sid - 1]
            if art.tag and art.tag not in tags:
                tags.append(art.tag)
            for s in art.sources:
                if s.url not in seen:
                    seen.add(s.url)
                    links.append({"name": s.name, "url": s.url})
    return links, ", ".join(tags)


def headlines_only(articles: list[Article], max_items: int) -> list[SummaryItem]:
    """AI 없이 테스트할 때: 원문 제목과 소개문을 그대로 보여 줍니다."""
    return [
        SummaryItem(
            headline=a.title,
            summary=a.snippet,
            links=[{"name": s.name, "url": s.url} for s in a.sources],
            tag=a.tag,
        )
        for a in articles[:max_items]
    ]


def summarize_section(client, section_name: str, articles: list[Article],
                      llm_cfg: dict, usage: Usage, log=print) -> list[SummaryItem]:
    if not articles:
        return []

    import anthropic  # AI를 쓸 때만 불러옵니다

    try:
        response = client.messages.create(
            model=llm_cfg["model"],
            max_tokens=llm_cfg["max_tokens"],
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_prompt(section_name, articles, llm_cfg["max_output_items"])}],
            output_config={
                "effort": llm_cfg["effort"],
                "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
            },
        )
    except anthropic.AuthenticationError:
        raise SystemExit("❌ Claude API 키가 올바르지 않아요. ANTHROPIC_API_KEY 값을 다시 확인해 주세요.")
    except anthropic.RateLimitError:
        log("   ⚠️  요청이 너무 많다고 해요(사용 한도). 이 섹션은 제목만 표시합니다.")
        return headlines_only(articles, llm_cfg["max_output_items"])
    except anthropic.APIStatusError as e:
        log(f"   ⚠️  AI 호출 실패({e.status_code}): {e.message}. 이 섹션은 제목만 표시합니다.")
        return headlines_only(articles, llm_cfg["max_output_items"])
    except anthropic.APIConnectionError:
        log("   ⚠️  AI 서버에 연결하지 못했어요. 이 섹션은 제목만 표시합니다.")
        return headlines_only(articles, llm_cfg["max_output_items"])

    usage.calls += 1
    usage.input_tokens += response.usage.input_tokens
    usage.output_tokens += response.usage.output_tokens

    if response.stop_reason != "end_turn":
        log(f"   ⚠️  AI 답변이 정상 종료되지 않았어요({response.stop_reason}). 이 섹션은 제목만 표시합니다.")
        return headlines_only(articles, llm_cfg["max_output_items"])

    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        log("   ⚠️  AI 답변을 읽지 못했어요. 이 섹션은 제목만 표시합니다.")
        return headlines_only(articles, llm_cfg["max_output_items"])

    items: list[SummaryItem] = []
    for it in data.get("items", [])[: llm_cfg["max_output_items"]]:
        links, tag = attach_links(it.get("source_ids", []), articles)
        if not links:
            continue  # 근거 링크가 없는 요약은 싣지 않습니다
        items.append(SummaryItem(headline=it["headline"], summary=it["summary"], links=links, tag=tag))
    return items

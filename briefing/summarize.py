"""2단계: 모든 기사를 '한 번에 통째로' AI에게 보내 하나의 브리핑으로 요약합니다.

결과 모양
- 오늘 꼭 알아야 할 3가지 (맨 위 3줄 요약)
- 나라/섹션별 '이슈' 묶음: 같은 사건 기사들을 하나로 묶고, 핵심 사실 3줄로 정리

비용·정확성 장치
- 하루 AI 호출은 딱 1번. (제미나이 무료 한도 안에서 충분)
- 기사 본문이 아니라 제목 + 짧은 소개문만 보냅니다.
- AI는 링크를 쓰지 않고 '기사 번호'만 답합니다. 실제 링크는 프로그램이 붙여서
  AI가 가짜 링크를 만들 수 없습니다.
- 답변 형식(JSON 틀)을 고정해서 항상 같은 모양으로 받습니다.
- AI가 실패하면 자동으로 '제목 모음' 모드로 넘어가서 사이트는 항상 갱신됩니다.

AI 선택: config.yaml 의 llm.provider 가 "gemini"(기본, 무료) 또는 "claude"
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from .collect import Article

SYSTEM_PROMPT = """당신은 한국 독자를 위한 국제 뉴스 브리핑 편집장입니다. 여러 나라 언론의 헤드라인과 짧은 소개문을 받아, 바쁜 사람이 1분 안에 오늘 세계에서 무슨 일이 있었는지 파악할 수 있는 한국어 브리핑을 만듭니다.

작성 원칙:
1. 기사 목록을 나열하지 말고 '이슈' 단위로 묶으세요. 같은 사건을 다룬 기사는 언론사가 달라도 하나의 이슈로 합칩니다.
2. 이슈마다 핵심 사실을 정확히 3줄로 씁니다. 1줄 = 무슨 일이 있었나(누가, 무엇을). 2줄 = 구체적 수치, 날짜, 발언 등 핵심 디테일. 3줄 = 배경이나 앞으로의 일정 등 맥락(입력에 있는 사실만).
3. 각 줄은 한 문장, 60자 안팎으로 짧고 명확하게 씁니다. "~했다"체를 씁니다.
4. 확인 가능한 사실만 씁니다. 논평, 감정적 표현, 추측, 평가는 빼고, 주장은 "OO는 ~라고 밝혔다"처럼 누구의 주장인지 밝힙니다.
5. 입력에 없는 내용은 절대 추가하지 마세요. 배경지식으로 빈칸을 채우지 않습니다.
6. 외국어 기사는 자연스러운 한국어로 옮기고, 고유명사는 널리 쓰이는 한국어 표기를 씁니다.
7. 중요도 순으로 정렬합니다. 여러 언론이 보도한 사건, 사회·경제적 영향이 큰 사건이 먼저입니다. 연예, 가십, 광고성, 단순 사건사고(작은 지진, 교통사고 등)는 빼세요.
8. 이슈 제목은 핵심을 담은 짧은 한 줄(25자 안팎)로 씁니다. 낚시성 표현은 금지입니다.
9. 맨 위 '오늘의 3줄'은 모든 섹션을 통틀어 가장 중요한 사건 3개를 각각 한 문장으로 씁니다.
10. 모든 항목에 근거가 된 기사 번호를 source_ids에 빠짐없이 적습니다.
11. '경제인 & 기업 동향' 섹션(section_id: people)은 사람·기업 단위로 정리합니다. 이슈 제목은 "인물/기업명: 핵심 행보" 형식으로 쓰고(예: "젠슨 황: 美 의회 청문회 출석"), 같은 인물의 기사는 한 이슈로 묶습니다. 발언은 누가 어디서 무엇이라고 했는지 사실대로 씁니다. 이 섹션은 이슈를 최대 10개까지 쓸 수 있습니다."""


def output_schema(section_ids: list[str]) -> dict:
    issue = {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "points": {"type": "array", "items": {"type": "string"}},
            "source_ids": {"type": "array", "items": {"type": "integer"}},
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
        "required": ["top3", "sections"],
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


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    model: str = ""

    def cost_usd(self, llm_cfg: dict) -> float:
        if llm_cfg.get("provider", "gemini") == "gemini":
            return 0.0  # 무료 한도 안에서 사용
        return (self.input_tokens * llm_cfg["price_input_per_million"]
                + self.output_tokens * llm_cfg["price_output_per_million"]) / 1_000_000


@dataclass
class SummaryItem:
    headline: str
    summary: str = ""                                  # 제목 모음 모드에서 쓰는 소개문
    points: list[str] = field(default_factory=list)    # AI 3줄 요약
    links: list[dict] = field(default_factory=list)    # [{"name": 언론사, "url": 링크}]
    tag: str = ""

    @property
    def outlet_count(self) -> int:
        return len({l["name"] for l in self.links})

    @property
    def verified(self) -> bool:
        """서로 다른 언론사 2곳 이상이 보도했으면 '복수 출처'."""
        return self.outlet_count >= 2


@dataclass
class Briefing:
    top3: list[SummaryItem]
    sections: list[dict]          # [{"id", "name", "items": [SummaryItem]}]
    ai_used: bool
    model: str = ""


# ---------------------------------------------------------------------------
# 입력 만들기 / 결과 해석
# ---------------------------------------------------------------------------

def build_prompt(sections: list[dict], llm_cfg: dict) -> tuple[str, list[Article]]:
    """모든 섹션의 기사에 전체 일련번호 [1], [2]... 를 붙여 하나의 입력으로 만듭니다."""
    numbered: list[Article] = []
    lines = [
        f"아래는 오늘 수집한 기사 목록입니다. 섹션마다 중요한 이슈를 최대 {llm_cfg['max_issues_per_section']}개까지 골라 정리하세요.",
        "섹션 순서와 section_id 는 그대로 유지하세요.",
        "",
    ]
    for sec in sections:
        lines.append(f"===== 섹션: {sec['name']} (section_id: {sec['id']}) =====")
        for a in sec["articles"]:
            numbered.append(a)
            i = len(numbered)
            outlets = ", ".join(sorted({s.name for s in a.sources})[:6])
            tag = f" [대상: {a.tag}]" if a.tag else ""
            lines.append(f"[{i}]{tag} ({a.source_count}개 언론: {outlets})")
            lines.append(f"제목: {a.title}")
            if a.snippet:
                lines.append(f"소개: {a.snippet}")
        lines.append("")
    return "\n".join(lines), numbered


def links_for(source_ids, numbered: list[Article], max_links: int = 6) -> tuple[list[dict], str]:
    links, tags, seen = [], [], set()
    for sid in source_ids or []:
        if isinstance(sid, int) and 1 <= sid <= len(numbered):
            art = numbered[sid - 1]
            if art.tag and art.tag not in tags:
                tags.append(art.tag)
            for s in art.sources:
                if s.url not in seen and s.name not in {l["name"] for l in links}:
                    seen.add(s.url)
                    links.append({"name": s.name, "url": s.url})
    return links[:max_links], ", ".join(tags)


def parse_result(data: dict, sections: list[dict], numbered: list[Article]) -> Briefing:
    top3 = []
    for t in data.get("top3", [])[:3]:
        links, _ = links_for(t.get("source_ids"), numbered, 3)
        if links and t.get("text"):
            top3.append(SummaryItem(headline=t["text"], links=links))

    by_id = {s.get("section_id"): s.get("issues", []) for s in data.get("sections", [])}
    out_sections = []
    for sec in sections:
        items = []
        for iss in by_id.get(sec["id"], []):
            links, tag = links_for(iss.get("source_ids"), numbered)
            if not links:
                continue  # 근거 링크 없는 요약은 싣지 않음
            points = [p.strip() for p in iss.get("points", []) if p and p.strip()][:3]
            items.append(SummaryItem(headline=iss.get("title", "").strip(), points=points, links=links, tag=tag))
        out_sections.append({"id": sec["id"], "name": sec["name"], "items": items})
    return Briefing(top3=top3, sections=out_sections, ai_used=True)


def headlines_only(sections: list[dict], per_section: int) -> Briefing:
    """AI 없이: 원문 제목과 소개문을 그대로 보여 줍니다."""
    out = []
    for sec in sections:
        items = [
            SummaryItem(headline=a.title, summary=a.snippet,
                        links=[{"name": s.name, "url": s.url} for s in a.sources][:6], tag=a.tag)
            for a in sec["articles"][:per_section]
        ]
        out.append({"id": sec["id"], "name": sec["name"], "items": items})
    return Briefing(top3=[], sections=out, ai_used=False)


# ---------------------------------------------------------------------------
# AI 호출 (제미나이 / 클로드)
# ---------------------------------------------------------------------------

def call_gemini(model: str, prompt: str, schema: dict, llm_cfg: dict, usage: Usage) -> dict:
    from google import genai
    from google.genai import types

    from google.genai import errors

    client = genai.Client()  # GEMINI_API_KEY 환경변수를 자동으로 읽음

    def ask(with_schema: bool):
        return client.models.generate_content(
            model=model,
            contents=prompt if with_schema else prompt + "\n\n반드시 top3, sections 키를 가진 JSON 하나만 출력하세요.",
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_json_schema=schema if with_schema else None,
                max_output_tokens=llm_cfg["max_tokens"],
            ),
        )

    try:
        resp = ask(True)
    except errors.ClientError as e:
        if e.code != 400:
            raise
        resp = ask(False)  # 형식(틀) 지정이 거절되면 틀 없이 한 번 더
    meta = resp.usage_metadata
    if meta:
        usage.input_tokens += meta.prompt_token_count or 0
        usage.output_tokens += (meta.candidates_token_count or 0) + (meta.thoughts_token_count or 0)
    usage.calls += 1
    if not resp.text:
        raise RuntimeError("빈 답변")
    return json.loads(resp.text)


def call_claude(model: str, prompt: str, schema: dict, llm_cfg: dict, usage: Usage) -> dict:
    import anthropic

    client = anthropic.Anthropic()
    with client.messages.stream(
        model=model,
        max_tokens=llm_cfg["max_tokens"],
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": llm_cfg.get("effort", "low"),
                       "format": {"type": "json_schema", "schema": strict_schema(schema)}},
    ) as stream:
        response = stream.get_final_message()
    usage.calls += 1
    usage.input_tokens += response.usage.input_tokens
    usage.output_tokens += response.usage.output_tokens
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"정상 종료 아님: {response.stop_reason}")
    text = next((b.text for b in response.content if b.type == "text"), "")
    return json.loads(text)


def make_briefing(sections: list[dict], llm_cfg: dict, usage: Usage, use_llm: bool, log=print) -> Briefing:
    per_section_fallback = llm_cfg.get("fallback_items_per_section", 8)
    if not use_llm or not any(s["articles"] for s in sections):
        return headlines_only(sections, per_section_fallback)

    provider = llm_cfg.get("provider", "gemini")
    prompt, numbered = build_prompt(sections, llm_cfg)
    schema = output_schema([s["id"] for s in sections])
    caller = call_gemini if provider == "gemini" else call_claude
    models = llm_cfg["gemini_models"] if provider == "gemini" else [llm_cfg["claude_model"]]

    import time

    def call_with_retry(model):
        """서버가 바쁘다(503)·한도 초과(429) 같은 일시적 오류면 잠깐 쉬었다가 다시 시도."""
        waits = llm_cfg.get("retry_waits_sec", [20, 60])
        for attempt in range(len(waits) + 1):
            try:
                return caller(model, prompt, schema, llm_cfg, usage)
            except Exception as e:
                msg = str(e)
                temporary = any(c in msg for c in ("503", "UNAVAILABLE", "overloaded", "500", "INTERNAL"))
                if not temporary or attempt == len(waits):
                    raise
                log(f"   … {model} 서버가 바빠요. {waits[attempt]}초 뒤 다시 시도 ({attempt + 1}/{len(waits)})")
                time.sleep(waits[attempt])

    log(f"🤖 AI 통합 요약 중... (기사 {len(numbered)}건, 입력 약 {len(prompt):,}자)")
    for model in models:
        try:
            data = call_with_retry(model)
            briefing = parse_result(data, sections, numbered)
            briefing.model = model
            usage.model = model
            if not any(s["items"] for s in briefing.sections):
                raise RuntimeError("요약 결과가 비어 있음")
            log(f"   ✓ {model} 로 요약 완료")
            return briefing
        except Exception as e:  # 한도 초과·모델 없음·형식 오류 등 → 다음 모델로
            log(f"   ⚠️  {model} 실패: {type(e).__name__}: {str(e)[:200]}")

    log("   ⚠️  모든 AI 호출이 실패해서 오늘은 제목 모음으로 표시합니다.")
    return headlines_only(sections, per_section_fallback)


def api_key_present(llm_cfg: dict) -> bool:
    if llm_cfg.get("provider", "gemini") == "gemini":
        return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
    return bool(os.getenv("ANTHROPIC_API_KEY"))


# ---------------------------------------------------------------------------
# AI가 실패한 날을 위한 '대신 요약' 지원
# ---------------------------------------------------------------------------

def save_inputs(folder, date_key: str, date_label: str, sections: list[dict], llm_cfg: dict) -> None:
    """오늘 모은 기사(제목·소개문·링크)와 AI에게 보낼 입력문을 저장합니다."""
    from pathlib import Path
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    data = {
        "date_key": date_key,
        "date_label": date_label,
        "sections": [
            {"id": s["id"], "name": s["name"], "articles": [
                {"title": a.title, "snippet": a.snippet, "tag": a.tag, "published": a.published.isoformat(),
                 "sources": [{"name": x.name, "url": x.url} for x in a.sources]}
                for a in s["articles"]]}
            for s in sections],
    }
    (folder / f"{date_key}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    prompt, _ = build_prompt(sections, llm_cfg)
    (folder / f"{date_key}.prompt.txt").write_text(
        "[작성 규칙]\n" + SYSTEM_PROMPT + "\n\n[출력 형식] top3, sections 키를 가진 JSON\n\n" + prompt,
        encoding="utf-8")


def load_inputs(path) -> tuple[str, str, list[dict]]:
    from datetime import datetime
    from pathlib import Path
    from .collect import Source
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    sections = []
    for s in data["sections"]:
        arts = [Article(title=a["title"], snippet=a["snippet"], tag=a.get("tag", ""),
                        published=datetime.fromisoformat(a["published"]),
                        sources=[Source(**x) for x in a["sources"]]) for a in s["articles"]]
        sections.append({"id": s["id"], "name": s["name"], "articles": arts})
    return data["date_key"], data["date_label"], sections

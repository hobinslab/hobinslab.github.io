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

SYSTEM_PROMPT = """당신은 한국 독자를 위한 국제 뉴스·경제 브리핑 편집장입니다. 여러 나라 언론의 기사 제목, 소개문, 같은 사건을 다룬 다른 언론의 보도 제목을 받아, 바쁜 사람이 한 번 읽으면 오늘 세계에서 무슨 일이 있었고 시장에 어떤 의미인지 머리에 들어오는 한국어 브리핑을 만듭니다.

작성 원칙:
1. 모든 글은 한국어로 씁니다. 영어·일본어 등 외국어 기사는 내용을 자연스러운 한국어로 번역해서 씁니다. 원문 제목을 그대로 옮기지 마세요. 고유명사는 널리 쓰이는 한국어 표기를 씁니다.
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
10. '경제인 & 기업 동향' 섹션(section_id: people)은 사람·기업 단위로 정리합니다. 제목은 "인물/기업명: 핵심 행보" 형식(예: "젠슨 황: 美 상원 청문회 출석"), 같은 인물의 기사는 한 이슈로 묶고, 최대 10개까지 씁니다. 근거가 제목 한 줄뿐이면 2줄만 써도 됩니다.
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
    published: str = ""                                # 기사가 처음 올라온 시간 (한국 시간 ISO, 예: 2026-12-09T06:30)
    prev: str = ""                                     # (이슈 추적) AI가 고른 어제 이슈 번호 "P3"
    change: str = ""                                   # (이슈 추적) 전날 대비 변동 한 줄
    ongoing_day: int = 0                               # (이슈 추적) 2 이상이면 '진행 중 · N일차'
    chain: str = ""                                    # (이슈 추적) 같은 이슈 묶음 표시 "처음 나온 날#번호"

    @property
    def outlet_count(self) -> int:
        return len({l["name"] for l in self.links})

    @property
    def verified(self) -> bool:
        """서로 다른 언론사 2곳 이상이 보도했으면 '복수 출처'."""
        return self.outlet_count >= 2


@dataclass
class MarketItem:
    text: str
    direction: str
    sectors: str
    links: list[dict] = field(default_factory=list)
    tickers: str = ""      # 관련 종목/티커
    horizon: str = ""      # 단기 / 중기
    risk: str = ""         # 반대 변수/리스크 한 줄


@dataclass
class Briefing:
    top3: list[SummaryItem]
    sections: list[dict]          # [{"id", "name", "items": [SummaryItem]}]
    ai_used: bool
    model: str = ""               # 누가(어떤 AI 모델로) 요약했는지
    summarized_at: str = ""       # 언제 요약했는지 (한국 시간)
    market_overview: str = ""
    market_items: list[MarketItem] = field(default_factory=list)
    market_flow: str = ""         # 시세 숫자로 본 시장 전체 흐름 (AI 해석 1~2문장)
    tokens: dict = field(default_factory=dict)   # {"in": 입력 토큰, "out": 출력 토큰, "estimated": 추정치인지}


# ---------------------------------------------------------------------------
# 입력 만들기 / 결과 해석
# ---------------------------------------------------------------------------

def build_prompt(sections: list[dict], llm_cfg: dict, extra: str = "") -> tuple[str, list[Article]]:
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
    if extra:  # 시장 흐름 숫자, 최근 이슈 목록 (짧은 참고 자료)
        lines.append(extra)
    return "\n".join(lines), numbered


def kst_iso(dt) -> str:
    """UTC 시간을 한국 시간 '2026-12-09T06:30' 형태로 바꿉니다."""
    from zoneinfo import ZoneInfo
    return dt.astimezone(ZoneInfo("Asia/Seoul")).isoformat(timespec="minutes")[:16] if dt else ""


def published_for(source_ids, numbered: list[Article]) -> str:
    """이슈의 근거 기사들 중 가장 먼저 올라온 시간 (= 이 뉴스가 처음 나온 시간)."""
    times = [numbered[sid - 1].published for sid in source_ids or []
             if isinstance(sid, int) and 1 <= sid <= len(numbered)]
    return kst_iso(min(times)) if times else ""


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


def split_mixed_issues(data: dict, numbered: list[Article], log=print) -> dict:
    """서로 관련 없는 기사들이 한 카드에 섞였는지 프로그램으로 점검합니다 (AI 호출 없음, 토큰 0).
    섞였으면 그 카드의 AI 요약은 버리고, 이야기별로 나눠 원문 제목·소개문 카드로 바꿉니다."""
    from .mixcheck import is_korean, story_groups, translate_ko
    for sec in data.get("sections") or []:
        new_issues = []
        for iss in sec.get("issues") or []:
            ids = []
            for sid in iss.get("source_ids") or []:
                if isinstance(sid, int) and 1 <= sid <= len(numbered) and sid not in ids:
                    ids.append(sid)
            groups = story_groups([f"{numbered[i - 1].title} {numbered[i - 1].snippet or ''}" for i in ids],
                                  [numbered[i - 1].tag for i in ids]) \
                if len(ids) >= 2 else [ids]
            if len(groups) < 2:
                new_issues.append(iss)
                continue
            log(f"   ⚠️  섞인 카드 감지 → 이야기별로 나눔: {str(iss.get('title', ''))[:40]} ({len(groups)}묶음)")
            for g in groups:
                a = numbered[ids[g[0]] - 1]
                new_issues.append({"title": a.title, "points": [a.snippet] if a.snippet else [],
                                   "source_ids": [ids[k] for k in g], "_raw": True})
        sec["issues"] = new_issues
    # 나뉜 카드가 외국어 원문이면 한국어로 번역 (Gemini 가벼운 모델 1회, 나뉜 카드가 있을 때만)
    raw = [iss for sec in data.get("sections") or [] for iss in sec.get("issues") or []
           if iss.pop("_raw", False) and not is_korean(iss["title"])]
    tr = translate_ko([{"i": n, "title": iss["title"], "snippet": (iss["points"] or [""])[0]}
                       for n, iss in enumerate(raw)], log)
    for n, iss in enumerate(raw):
        if n in tr:
            iss["title"] = str(tr[n]["title"]).strip()
            point = str(tr[n].get("point") or "").strip()
            iss["points"] = [point] if point else []
    return data


def parse_result(data: dict, sections: list[dict], numbered: list[Article]) -> Briefing:
    data = split_mixed_issues(data, numbered)
    top3 = []
    for t in data.get("top3", [])[:3]:
        links, _ = links_for(t.get("source_ids"), numbered, 3)
        if links and t.get("text"):
            top3.append(SummaryItem(headline=t["text"], links=links,
                                    published=published_for(t.get("source_ids"), numbered)))

    by_id = {s.get("section_id"): s.get("issues", []) for s in data.get("sections", [])}
    out_sections = []
    for sec in sections:
        items = []
        for iss in by_id.get(sec["id"], []):
            links, tag = links_for(iss.get("source_ids"), numbered)
            if not links:
                continue  # 근거 링크 없는 요약은 싣지 않음
            points = [p.strip() for p in iss.get("points", []) if p and p.strip()][:3]
            items.append(SummaryItem(headline=iss.get("title", "").strip(), points=points, links=links, tag=tag,
                                     published=published_for(iss.get("source_ids"), numbered),
                                     prev=str(iss.get("prev") or "").strip(),
                                     change=str(iss.get("change") or "").strip()))
        out_sections.append({"id": sec["id"], "name": sec["name"], "items": items})
    mi = data.get("market_impact") or {}
    market_items = []
    for m in (mi.get("items") or [])[:6]:
        links, _ = links_for(m.get("source_ids"), numbered, 3)
        if m.get("text"):
            market_items.append(MarketItem(text=m["text"], direction=m.get("direction", "혼재"),
                                           sectors=m.get("sectors", ""), links=links,
                                           tickers=(m.get("tickers") or "").strip(),
                                           horizon=(m.get("horizon") or "").strip(),
                                           risk=(m.get("risk") or "").strip()))
    return Briefing(top3=top3, sections=out_sections, ai_used=True, summarized_at=now_kst_label(),
                    market_overview=(mi.get("overview") or "").strip(), market_items=market_items,
                    market_flow=(mi.get("flow") or "").strip())


def now_kst_label() -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("Asia/Seoul")).strftime("%m월 %d일 %H:%M")


def headlines_only(sections: list[dict], per_section: int) -> Briefing:
    """AI 없이: 원문 제목과 소개문을 그대로 보여 줍니다."""
    out = []
    for sec in sections:
        items = [
            SummaryItem(headline=a.title, summary=a.snippet,
                        links=[{"name": s.name, "url": s.url} for s in a.sources][:6], tag=a.tag,
                        published=kst_iso(a.published))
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
            contents=prompt if with_schema else prompt + "\n\n반드시 top3, sections, market_impact 키를 가진 JSON 하나만 출력하세요.",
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


def make_briefing(sections: list[dict], llm_cfg: dict, usage: Usage, use_llm: bool, log=print,
                  extra: str = "") -> Briefing:
    per_section_fallback = llm_cfg.get("fallback_items_per_section", 8)
    if not use_llm or not any(s["articles"] for s in sections):
        return headlines_only(sections, per_section_fallback)

    provider = llm_cfg.get("provider", "gemini")
    prompt, numbered = build_prompt(sections, llm_cfg, extra)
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

def limit_for_claude(sections: list[dict], limits: dict | None) -> list[dict]:
    """Claude 구독 사용량을 아끼려고, Claude에게 줄 기사 수와 글자 수를 한도 안으로 줄입니다 (원본은 그대로)."""
    from dataclasses import replace
    if not limits:
        return sections
    per = int(limits.get("max_articles_per_section", 12))
    snip = int(limits.get("snippet_max_chars", 200))
    cap = int(limits.get("max_prompt_chars", 30000))
    out = [{**s, "articles": [replace(a, snippet=(a.snippet or "")[:snip]) for a in s["articles"][:per]]}
           for s in sections]
    def size():
        return sum(len(a.title) + len(a.snippet or "") + 60 for s in out for a in s["articles"]) + 9000
    while size() > cap:
        biggest = max(out, key=lambda s: len(s["articles"]))
        if len(biggest["articles"]) <= 3:
            break
        biggest["articles"].pop()
    return out


def save_inputs(folder, date_key: str, date_label: str, sections: list[dict], llm_cfg: dict,
                claude_limits: dict | None = None, extra: str = "") -> None:
    """오늘 모은 기사(제목·소개문·링크)와 AI에게 보낼 입력문을 저장합니다.
    이 파일은 Claude 구독으로 요약할 때만 쓰이므로 claude_limits 한도만큼만 담습니다."""
    from pathlib import Path
    sections = limit_for_claude(sections, claude_limits)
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
    prompt, _ = build_prompt(sections, llm_cfg, extra)
    (folder / f"{date_key}.prompt.txt").write_text(
        "[작성 규칙]\n" + SYSTEM_PROMPT + "\n\n[출력 형식] 아래 JSON 스키마를 따르는 JSON 하나. 맨 위에 \"model\" 키로 요약한 AI 모델 이름도 넣으세요.\n"
        + json.dumps(output_schema([s["id"] for s in sections]), ensure_ascii=False) + "\n\n" + prompt,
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

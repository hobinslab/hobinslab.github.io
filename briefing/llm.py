"""AI 호출 (제미나이 / 클로드). 실제 API 를 부르는 코드만 모아 둔 곳."""

from __future__ import annotations

import json
import os

from .gemini_opts import thinking_options
from .models import Usage
from .prompts import SYSTEM_PROMPT, strict_schema

# ---------------------------------------------------------------------------

def call_gemini(model: str, prompt: str, schema: dict, llm_cfg: dict, usage: Usage) -> dict:
    from google import genai
    from google.genai import types

    from google.genai import errors

    client = genai.Client()  # GEMINI_API_KEY 환경변수를 자동으로 읽음

    thinking = thinking_options(model, llm_cfg.get("gemini_thinking", "low"))

    def ask(with_schema: bool, with_thinking: bool):
        return client.models.generate_content(
            model=model,
            contents=prompt if with_schema else prompt + "\n\n반드시 top3, sections, market_impact 키를 가진 JSON 하나만 출력하세요.",
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_json_schema=schema if with_schema else None,
                max_output_tokens=llm_cfg["max_tokens"],
                thinking_config=types.ThinkingConfig(**thinking) if with_thinking else None,
            ),
        )

    # 설정이 거절되면(400) 생각 단계 지정 → 형식(틀) 지정 순서로 하나씩 빼고 다시 시도
    tries = ([(True, True)] if thinking else []) + [(True, False), (False, False)]
    for i, (with_schema, with_thinking) in enumerate(tries):
        try:
            resp = ask(with_schema, with_thinking)
            break
        except errors.ClientError as e:
            if e.code != 400 or i == len(tries) - 1:
                raise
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


def api_key_present(llm_cfg: dict) -> bool:
    if llm_cfg.get("provider", "gemini") == "gemini":
        return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
    return bool(os.getenv("ANTHROPIC_API_KEY"))

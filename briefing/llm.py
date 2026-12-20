"""AI 호출 (제미나이 / 클로드). 실제 API 를 부르는 코드만 모아 둔 곳."""

from __future__ import annotations

import json
import os

from .models import Usage
from .prompts import SYSTEM_PROMPT, strict_schema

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


def api_key_present(llm_cfg: dict) -> bool:
    if llm_cfg.get("provider", "gemini") == "gemini":
        return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
    return bool(os.getenv("ANTHROPIC_API_KEY"))

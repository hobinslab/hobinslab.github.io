"""제미나이 '생각(thinking)' 토큰 줄이기 설정. 아침 브리핑·지금 뉴스·속보가 같이 씁니다.

- Flash 모델은 기본으로 속으로 길게 '생각'하면서 토큰을 많이 씁니다. 뉴스 정리에는 낮은 단계면 충분합니다.
- Flash-Lite 는 기본값이 이미 최소라서 건드리지 않습니다.
- 단계는 config.yaml 의 llm.gemini_thinking 에서 바꿉니다 ("default" 면 모델 기본값 그대로).
"""

from __future__ import annotations

BUDGET_25 = {"low": 1024, "medium": 4096, "high": 12288}   # 2.5 모델은 단계 대신 토큰 수로 지정


def thinking_options(model: str, level: str = "low") -> dict | None:
    """types.ThinkingConfig 에 넣을 값. 건드릴 필요가 없으면 None."""
    level = (level or "default").lower()
    if level == "default" or "flash-lite" in model:
        return None
    if model.startswith("gemini-2.5"):
        return {"thinking_budget": BUDGET_25[level]} if level in BUDGET_25 else None
    return {"thinking_level": level}

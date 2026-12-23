"""속보 감지 실행 파일 (하루에 여러 번 GitHub Actions 가 실행)

  python breaking.py                # 헤드라인 확인 → 속보 판정 → (Gemini 로만) 요약 → 사이트 맨 위 갱신
  python breaking.py --render-only  # 저장된 속보로 사이트 첫 화면만 다시 그리기

⚠️ 속보 요약은 Gemini 무료 API만 씁니다. Claude 는 절대 쓰지 않습니다.
"""

import sys
from pathlib import Path

import yaml

from briefing.breaking import run

ROOT = Path(__file__).parent

if __name__ == "__main__":
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    bcfg = dict(cfg["breaking"])
    bcfg.setdefault("gemini_models", cfg["llm"]["gemini_models"])
    bcfg.setdefault("gemini_thinking", cfg["llm"].get("gemini_thinking", "low"))
    run(ROOT, bcfg, render_only="--render-only" in sys.argv)

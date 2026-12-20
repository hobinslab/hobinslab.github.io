"""AI가 실패한 날, Claude가 직접 쓴 요약(JSON)을 사이트에 반영하는 도구.

사용법:  python apply_summary.py inputs/2026-12-08.json summary.json
- inputs/날짜.json        : main.py 가 저장한 그날의 기사 목록
- inputs/날짜.prompt.txt  : 같은 입력문 (이걸 읽고 요약을 씁니다)
- summary.json            : {"top3": [...], "sections": [...]} 형식의 요약 (기사 번호로 출처 표시)
"""

import json
import sys
from pathlib import Path

import yaml

from briefing import tracking
from briefing.render import save_site
from briefing.summarize import build_prompt, load_inputs, parse_result

ROOT = Path(__file__).parent


def main() -> None:
    inputs_path, summary_path = sys.argv[1], sys.argv[2]
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    date_key, date_label, sections = load_inputs(inputs_path)
    _, numbered = build_prompt(sections, cfg["llm"])
    data = json.loads(Path(summary_path).read_text(encoding="utf-8"))
    briefing = parse_result(data, sections, numbered)
    briefing.model = data.get("model", "claude")  # 요약한 AI 모델 이름
    # 이슈 추적: 아침 수집 때 프롬프트에 넣었던 것과 같은 '최근 이슈 목록'으로 N일차 계산
    tcfg = cfg.get("issue_tracking") or {}
    if tcfg.get("enabled"):
        refs = tracking.recent_refs(ROOT / "docs" / "data", date_key, tcfg.get("days", 3),
                                    tcfg.get("per_section", 3), tcfg.get("max_lines", 40))
        tracking.apply(briefing, refs, date_key)
    # Claude 구독은 실제 토큰 수를 알 수 없어서 글자 수로 대략 계산합니다 (한글 약 1.3자 = 1토큰).
    prompt_file = Path(inputs_path).with_suffix(".prompt.txt")
    in_chars = len(prompt_file.read_text(encoding="utf-8")) if prompt_file.exists() else 0
    out_chars = len(json.dumps(data, ensure_ascii=False))
    briefing.tokens = {"in": round(in_chars / 1.3), "out": round(out_chars / 1.3), "estimated": True}
    if not any(s["items"] for s in briefing.sections):
        raise SystemExit("요약 결과가 비어 있어요. 기사 번호(source_ids)를 확인해 주세요.")
    page = save_site(ROOT / "docs", date_key, date_label, briefing, "", cfg.get("claude_limits"))
    print(f"반영 완료: {page}")


if __name__ == "__main__":
    main()

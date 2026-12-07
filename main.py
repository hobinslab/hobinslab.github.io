"""글로벌 팩트 브리핑 - 실행 파일

사용법 (터미널에서)
  python main.py                 # 전부 실행: 수집 → AI 요약 → 웹페이지 → 이메일
  python main.py --no-llm        # AI 없이 테스트 (API 키 없어도 됨, 무료)
  python main.py --no-email      # 이메일은 보내지 않기
  python main.py --only kr,us    # 특정 나라만 (config.yaml 의 id)
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from briefing.collect import collect_people_companies, collect_section
from briefing.mailer import email_configured, send_email
from briefing.render import build_html, build_text, save_site
from briefing.summarize import Usage, headlines_only, summarize_section

ROOT = Path(__file__).parent


def main() -> None:
    parser = argparse.ArgumentParser(description="글로벌 팩트 브리핑")
    parser.add_argument("--no-llm", action="store_true", help="AI 요약 없이 제목만 (테스트용)")
    parser.add_argument("--no-email", action="store_true", help="이메일 보내지 않기")
    parser.add_argument("--only", default="", help="이 나라 id만 실행 (예: kr,us)")
    parser.add_argument("--config", default=str(ROOT / "config.yaml"))
    args = parser.parse_args()

    # 내 컴퓨터에서 실행할 때 .env 파일의 비밀값을 읽어옵니다 (GitHub에선 Secrets가 대신함)
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    settings, llm_cfg = cfg["settings"], cfg["llm"]
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    now = datetime.now(timezone.utc)
    local_now = now.astimezone(ZoneInfo(settings["timezone"]))
    date_key = local_now.strftime("%Y-%m-%d")
    weekday = "월화수목금토일"[local_now.weekday()]
    date_label = local_now.strftime(f"%Y년 %m월 %d일 ({weekday})")

    use_llm = not args.no_llm
    notice = ""
    client = None
    if use_llm:
        if not os.getenv("ANTHROPIC_API_KEY"):
            print("⚠️  ANTHROPIC_API_KEY 가 없어서 AI 요약 없이 제목만 정리합니다.")
            use_llm = False
        else:
            import anthropic
            client = anthropic.Anthropic()
    if not use_llm:
        notice = "현재 무료 버전: AI 요약 없이 각국 언론의 원문 제목·소개문과 링크를 모아 보여 줍니다."

    usage = Usage()
    sections: list[dict] = []

    # ---- 1) 국가별 ----
    for country in cfg["countries"]:
        if not country.get("enabled") or (only and country["id"] not in only):
            continue
        print(f"\n📥 [{country['name']}] 수집 중...")
        articles = collect_section(country["feeds"], settings, now)
        if use_llm:
            print(f"🤖 [{country['name']}] AI 요약 중... (기사 {len(articles)}건)")
            items = summarize_section(client, f"{country['name']} 국가별 팩트 요약", articles, llm_cfg, usage)
        else:
            items = headlines_only(articles, llm_cfg["max_output_items"])
        sections.append({"id": country["id"], "name": f"{country['name']}", "items": items})

    # ---- 2) 인물 & 기업 ----
    pc = cfg.get("people_companies", {})
    if pc.get("enabled") and (not only or "people" in only):
        print(f"\n📥 [{pc['name']}] 수집 중...")
        articles = collect_people_companies(pc, settings, now)
        if use_llm:
            print(f"🤖 [{pc['name']}] AI 요약 중... (기사 {len(articles)}건)")
            pc_llm = dict(llm_cfg, max_output_items=llm_cfg["max_output_items"] * 2)
            items = summarize_section(client, pc["name"], articles, pc_llm, usage)
        else:
            items = headlines_only(articles, llm_cfg["max_output_items"] * 2)
        sections.append({"id": "people", "name": pc["name"], "items": items})

    if not any(s["items"] for s in sections):
        print("\n❌ 수집된 기사가 하나도 없어요. 인터넷 연결이나 config.yaml 의 피드 주소를 확인해 주세요.")
        sys.exit(1)

    # ---- 3) 웹페이지 저장 ----
    page = save_site(ROOT / "docs", date_key, date_label, sections, notice)
    print(f"\n🌐 웹페이지 저장 완료: {page}")

    if use_llm:
        print(f"💰 AI 사용량: 호출 {usage.calls}회, 입력 {usage.input_tokens:,} / 출력 {usage.output_tokens:,} 토큰"
              f" → 약 ${usage.cost_usd(llm_cfg):.4f}")

    # ---- 4) 이메일 ----
    if args.no_email:
        print("✉️  --no-email 옵션이라 이메일은 건너뜁니다.")
    elif not email_configured():
        print("✉️  이메일 설정(SMTP_USER / SMTP_PASSWORD / EMAIL_TO)이 없어서 건너뜁니다.")
    else:
        send_email(f"[글로벌 팩트 브리핑] {date_label}",
                   build_html(date_label, sections, notice),
                   build_text(date_label, sections))
        print("✉️  이메일 발송 완료!")

    print("\n✅ 끝!")


if __name__ == "__main__":
    main()

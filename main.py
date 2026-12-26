"""글로벌 팩트 브리핑 - 실행 파일

사용법 (터미널에서)
  python main.py                 # 전부 실행: 수집 → AI 요약 → 웹페이지 → 이메일
  python main.py --no-llm        # AI 없이 테스트 (API 키 없어도 됨, 무료)
  python main.py --no-email      # 이메일은 보내지 않기
  python main.py --only kr,us    # 특정 나라만 (config.yaml 의 id)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from briefing import market, tracking
from briefing.collect import collect_people_companies, collect_section
from briefing.mailer import email_configured, send_email
from briefing.render import build_html, build_text, save_site
from briefing.summarize import Usage, api_key_present, make_briefing, save_inputs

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

    # Actions 의 "Run workflow" 에서 고른 모드가 있으면 그걸 우선 씁니다.
    mode = (os.environ.get("SUMMARY_MODE") or "").strip() or cfg.get("summary_mode", "auto")
    print(f"ℹ️  요약 모드: {mode}")
    done_file = ROOT / "docs" / "data" / f"{date_key}.json"
    skip_if_done = bool(os.environ.get("SKIP_IF_DONE"))   # 자동 실행과 버튼 기본값은 켜짐. 버튼에서 체크를 끄면 새로 만듦
    if skip_if_done and local_now.hour < 6:
        # GitHub 크론이 밤 12시를 넘겨 늦게 돌면 '내일' 브리핑이 새벽에 만들어져 아침 실행을 막아 버림
        print("ℹ️  어제 예약이 새벽에 늦게 실행된 거라 건너뜁니다. 오늘 브리핑은 아침에 만듭니다.")
        return
    if skip_if_done and done_file.exists():
        try:
            if json.loads(done_file.read_text(encoding="utf-8")).get("ai_used"):
                print("✅ 오늘 요약본이 이미 있어서 다시 만들지 않습니다.")
                return
        except (ValueError, OSError):
            pass
    if skip_if_done and done_file.exists() and mode not in ("auto", "gemini"):
        print("ℹ️  재시도는 제미나이 모드에서만 합니다.")
        return
    if mode == "claude_api":
        llm_cfg = dict(llm_cfg, provider="claude")   # 유료 Claude API 로 바로 요약
    elif mode in ("auto", "gemini"):
        llm_cfg = dict(llm_cfg, provider="gemini")
    use_llm = not args.no_llm and mode in ("auto", "gemini", "claude_api")
    if mode == "claude":
        print("ℹ️  요약 모드가 'claude' 라서 수집만 하고, 요약은 Claude가 이어서 합니다.")
    if use_llm and not api_key_present(llm_cfg):
        print("⚠️  AI API 키(GEMINI_API_KEY 또는 ANTHROPIC_API_KEY)가 없어서 AI 요약 없이 제목만 정리합니다.")
        use_llm = False

    usage = Usage()
    raw_sections: list[dict] = []

    # ---- 1) 수집: 국가별 ----
    for country in cfg["countries"]:
        if not country.get("enabled") or (only and country["id"] not in only):
            continue
        print(f"\n📥 [{country['name']}] 수집 중...")
        articles = collect_section(country["feeds"], settings, now)
        raw_sections.append({"id": country["id"], "name": country["name"], "articles": articles})

    # ---- 1) 수집: 인물 & 기업 ----
    pc = cfg.get("people_companies", {})
    if pc.get("enabled") and (not only or "people" in only):
        print(f"\n📥 [{pc['name']}] 수집 중...")
        articles = collect_people_companies(pc, settings, now)
        raw_sections.append({"id": "people", "name": pc["name"], "articles": articles})

    if not any(s["articles"] for s in raw_sections):
        print("\n❌ 수집된 기사가 하나도 없어요. 인터넷 연결이나 config.yaml 의 피드 주소를 확인해 주세요.")
        sys.exit(1)

    # ---- 1.4) 주식시장 전체 흐름 (시세 숫자, AI 안 씀) + 최근 이슈 목록 → AI 에게 짧게 같이 전달 ----
    data_dir = ROOT / "docs" / "data"
    mcfg = cfg.get("market") or {}
    snap = None
    if mcfg.get("enabled"):
        try:
            mpath = data_dir / "market.json"
            snap = market.fetch_snapshot(mcfg, prev=market.load(mpath))
            if market.has_data(snap):
                market.save(mpath, snap)
        except Exception as e:  # 시세 때문에 아침 브리핑이 실패하면 안 됨
            print(f"   (시세 가져오기 건너뜀: {e})")
    tcfg = cfg.get("issue_tracking") or {}
    refs = tracking.recent_refs(data_dir, date_key, tcfg.get("days", 3), tcfg.get("per_section", 3),
                                tcfg.get("max_lines", 40)) if tcfg.get("enabled") else {}
    extra = market.prompt_block(snap) + tracking.prompt_block(refs, date_key)

    # ---- 1.5) 수집 결과 저장 (AI가 실패한 날 Claude가 같은 입력으로 대신 요약할 수 있게) ----
    save_inputs(ROOT / "inputs", date_key, date_label, raw_sections, llm_cfg, cfg.get("claude_limits"), extra)

    # ---- 2) 전체를 한 번에 AI 요약 ----
    print()
    briefing = make_briefing(raw_sections, llm_cfg, usage, use_llm, extra=extra)
    tracking.apply(briefing, refs, date_key)
    if briefing.ai_used:
        briefing.tokens = {"in": usage.input_tokens, "out": usage.output_tokens, "estimated": False}
        notice = ""
    elif mode in ("claude", "auto"):
        notice = "AI 요약을 준비하고 있어요. 잠시 뒤 요약본으로 바뀝니다. 그동안은 원문 제목과 링크를 보여 드려요."
    else:
        notice = "오늘은 AI 요약 없이 각국 언론의 원문 제목·소개문과 링크를 모아 보여 줍니다."

    # ---- 3) 웹페이지 저장 ----
    # 이미 AI 요약본이 올라가 있는데 이번 요약이 실패했다면, 기존 요약본을 지우지 않고 그대로 둡니다.
    existing = ROOT / "docs" / "data" / f"{date_key}.json"
    keep_old = False
    if not briefing.ai_used and existing.exists():
        try:
            keep_old = json.loads(existing.read_text(encoding="utf-8")).get("ai_used", False)
        except (ValueError, OSError):
            keep_old = False
    if keep_old:
        print("\n🌐 이번 AI 요약은 실패했지만, 오늘 이미 올라간 요약본이 있어서 그대로 둡니다.")
    else:
        page = save_site(ROOT / "docs", date_key, date_label, briefing, notice, cfg.get("claude_limits"))
        print(f"\n🌐 웹페이지 저장 완료: {page}")

    if briefing.ai_used:
        print(f"💰 AI 사용량 ({usage.model}): 호출 {usage.calls}회, 입력 {usage.input_tokens:,} / 출력 {usage.output_tokens:,} 토큰"
              f" → {'무료 한도 사용' if llm_cfg.get('provider','gemini')=='gemini' else f'약 ${usage.cost_usd(llm_cfg):.4f}'}")

    # ---- 4) 이메일 ----
    if args.no_email:
        print("✉️  --no-email 옵션이라 이메일은 건너뜁니다.")
    elif not email_configured():
        print("✉️  이메일 설정(SMTP_USER / SMTP_PASSWORD / EMAIL_TO)이 없어서 건너뜁니다.")
    else:
        try:
            send_email(f"[글로벌 팩트 브리핑] {date_label}",
                       build_html(date_label, briefing, notice),
                       build_text(date_label, briefing))
            print("✉️  이메일 발송 완료!")
        except Exception as e:  # 이메일이 실패해도 사이트는 그대로 저장돼야 함
            # 오류 내용에는 받는 사람 주소가 들어 있을 수 있어서 종류와 코드만 남깁니다 (로그는 공개).
            code = getattr(e, "smtp_code", "")
            print(f"::warning::이메일 발송 실패, 사이트 저장은 계속합니다: {type(e).__name__} {code}".rstrip())

    print("\n✅ 끝!")


if __name__ == "__main__":
    main()

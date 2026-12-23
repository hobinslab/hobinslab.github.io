"""'지금 뉴스' 실행 파일: 사이트의 [지금 최신 뉴스 요약] 버튼을 누르면 GitHub Actions(now.yml)가 실행합니다.

  python now.py              # 최근 몇 시간 뉴스 수집 → Gemini 로만 요약 → docs/data/now.json + docs/now.html
  python now.py --no-llm     # AI 없이 제목만 (테스트용)
  python now.py --page-only  # docs/now.html 화면 틀만 다시 만들기

⚠️ 지금 뉴스 요약은 Gemini 무료 API만 씁니다. Claude 는 절대 쓰지 않습니다
   (Claude 로 넘어가는 코드가 없고, 워크플로에도 Claude 키를 넘기지 않습니다).
   Gemini 가 실패하면 원문 제목 + 링크만 보여 줍니다.
아침 브리핑(index.html, 날짜별 json)과 속보 칸은 건드리지 않습니다.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from briefing import collect, seo
from briefing.render import CSS, FONTS, FOOTER, _item_html, _links_html, _market_html, _model_label, app_head
from briefing.summarize import Usage, make_briefing

ROOT = Path(__file__).parent
KST = ZoneInfo("Asia/Seoul")
REPO = "hobinslab/hobinslab.github.io"


def gather(cfg: dict, settings: dict, now: datetime) -> list[dict]:
    """아침 브리핑과 같은 나라·인물 목록에서, 최근 몇 시간 기사만 모읍니다."""
    fast = dict(settings, fetch_article_summary=False)   # 요약문은 아래에서 한꺼번에 동시에 읽음
    sections = []
    for c in cfg["countries"]:
        if c.get("enabled"):
            print(f"📥 [{c['name']}]")
            sections.append({"id": c["id"], "name": c["name"], "articles": collect.collect_section(c["feeds"], fast, now)})
    pc = cfg.get("people_companies", {})
    if pc.get("enabled"):
        print(f"📥 [{pc['name']}]")
        sections.append({"id": "people", "name": pc["name"], "articles": collect.collect_people_companies(pc, fast, now)})
    n = collect.enrich([a for s in sections for a in s["articles"]], settings)
    print(f"   기사 요약문 추가 {n}건")
    return sections


def fragment(briefing, hours: int) -> tuple[str, str]:
    """화면에 끼울 HTML 조각 (탭 + 핵심 + 섹션 + 증시)."""
    tabs, body = [], []
    if briefing.top3:
        tabs.append('<a href="#top">핵심</a>')
        lis = "".join(f'<li><div><p>{escape(i.headline)}</p><div class="src">{_links_html(i, 3)}</div></div></li>'
                      for i in briefing.top3)
        body.append(f'<section id="top" class="top card"><h2 class="sec">지금 핵심 <small>TOP 3</small></h2><ol>{lis}</ol></section>')
    for sec in briefing.sections:
        short = "경제인·기업" if sec["id"] == "people" else sec["name"]
        tabs.append(f'<a href="#s-{escape(sec["id"])}">{escape(short)}</a>')
        items = "".join(_item_html(it) for it in sec["items"]) or f"<p class='notice'>최근 {hours}시간 안에 나온 기사가 없습니다.</p>"
        body.append(f'<section id="s-{escape(sec["id"])}" class="card"><h2 class="sec">{escape(sec["name"])}'
                    f'<small>{len(sec["items"])}건</small></h2>{items}</section>')
    market = _market_html(briefing)
    if market:
        tabs.append('<a href="#market">증시 영향</a>')
        body.append(market)
    nav = f'<nav class="tabs">{"".join(tabs)}</nav>' if tabs else ""
    return nav, "".join(body)


def write_page(docs: Path, cooldown_min: int) -> None:
    head = seo.head_tags("지금 뉴스 · 글로벌 팩트 브리핑", "now.html",
                         "최근 몇 시간 세계 뉴스를 그때그때 모아 정리합니다.") + FONTS + app_head("")
    (docs / "now.html").write_text(PAGE.replace("%%CSS%%", CSS).replace("%%HEAD%%", head)
                                   .replace("%%COOLDOWN%%", str(cooldown_min))
                                   .replace("%%FOOTER%%", escape(FOOTER))
                                   .replace("%%REPO%%", REPO), encoding="utf-8")


def main() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    ncfg = cfg.get("now", {}) or {}
    docs = ROOT / "docs"
    (docs / "data").mkdir(parents=True, exist_ok=True)
    cooldown = int(ncfg.get("cooldown_min", 2))
    write_page(docs, cooldown)
    if "--page-only" in sys.argv:
        print("✅ docs/now.html 만 다시 만들었습니다.")
        return

    now = datetime.now(timezone.utc)
    out = docs / "data" / "now.json"
    if out.exists() and "--force" not in sys.argv:
        try:
            last = datetime.fromisoformat(json.loads(out.read_text(encoding="utf-8"))["generated_at"])
            if now - last < timedelta(minutes=cooldown):
                print(f"ℹ️  {cooldown}분 안에 이미 만들었어요. 그대로 둡니다.")
                return
        except (ValueError, KeyError, OSError):
            pass

    hours = int(ncfg.get("hours_window", 6))
    settings = dict(cfg["settings"], hours_window=hours,
                    max_items_per_section=int(ncfg.get("max_items_per_section", 14)))
    sections = gather(cfg, settings, now)

    # ⚠️ 요약은 Gemini 전용. provider 를 gemini 로 고정하고 모델 목록도 Gemini 만 넘깁니다.
    llm_cfg = dict(cfg["llm"], provider="gemini",
                   gemini_models=ncfg.get("gemini_models") or cfg["llm"]["gemini_models"],
                   retry_waits_sec=ncfg.get("retry_waits_sec", [10, 30]))
    has_key = bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
    use_llm = has_key and "--no-llm" not in sys.argv and any(s["articles"] for s in sections)
    if not has_key:
        print("⚠️  GEMINI_API_KEY 가 없어서 제목만 정리합니다.")
    usage = Usage()
    briefing = make_briefing(sections, llm_cfg, usage, use_llm)

    nav, body = fragment(briefing, hours)
    local = now.astimezone(KST)
    payload = {
        "generated_at": now.isoformat(timespec="seconds"),
        "label": f"{local.month}월 {local.day}일 {local:%H:%M}",
        "hours": hours,
        "ai_used": briefing.ai_used,
        "model": briefing.model,
        "model_label": _model_label(briefing.model) if briefing.ai_used else "",
        "tokens": {"in": usage.input_tokens, "out": usage.output_tokens} if briefing.ai_used else {},
        "issues": sum(len(s["items"]) for s in briefing.sections),
        "outlets": len({l["name"] for s in briefing.sections for it in s["items"] for l in it.links}),
        "notice": "" if briefing.ai_used else "Gemini 요약이 지금 안 돼서 원문 제목과 링크만 보여 드려요. 잠시 뒤 다시 눌러 보세요.",
        "nav": nav,
        "html": body,
    }
    out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"✅ 저장: {out} (이슈 {payload['issues']}개, AI={'예 ' + briefing.model if briefing.ai_used else '아니오'})")


# ---------------------------------------------------------------------------
# docs/now.html 화면 (데이터는 data/now.json 을 읽어서 그림)
# 버튼: 이 폰 브라우저에만 저장한 GitHub 열쇠(토큰)로 now.yml 실행을 요청합니다.
#       열쇠는 사이트 코드에 들어 있지 않아서, 다른 사람은 버튼을 눌러도 실행할 수 없습니다.
# ---------------------------------------------------------------------------

PAGE = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>지금 뉴스 · 글로벌 팩트 브리핑</title>
<meta name="robots" content="noindex">
<style>%%CSS%%
.runbtn{display:block;width:100%;border:0;background:var(--ink);color:var(--card-solid);font:inherit;font-size:16px;font-weight:700;
  padding:15px 18px;border-radius:999px;cursor:pointer;margin-top:4px}
.runbtn[disabled]{opacity:.55;cursor:default}
.status{font-size:14px;color:var(--sub);margin:12px 2px 0;min-height:1em}
.status b{color:var(--ink)}
.setup{display:none;margin-top:14px;background:var(--chip);border-radius:18px;padding:16px;font-size:14px;color:var(--sub)}
.setup ol{margin:6px 0 10px;padding-left:20px}.setup li{margin:4px 0}
.setup input{width:100%;font:inherit;font-size:14px;padding:11px 13px;border-radius:12px;border:1px solid var(--line);background:#fff;margin:6px 0}
.setup .pillbtn{border:0;cursor:pointer;font:inherit;font-size:13px;font-weight:600}
.small{font-size:12px;color:var(--muted)}
.small a{color:var(--muted)}
</style>%%HEAD%%</head>
<body><div class="wrap">
<header class="hero card">
<div class="topline"><span class="brand"><b>F</b>팩트브리핑</span><a class="pillbtn" href="./">오늘 브리핑</a></div>
<div class="date" id="when">아직 만든 적 없음</div>
<h1>지금 세계에서<br>일어나는 일</h1>
<div class="stats"><div class="stat"><strong id="n-issues">-</strong><span>정리한 이슈</span></div>
<div class="stat"><strong id="n-outlets">-</strong><span>참고한 언론</span></div>
<div class="stat"><strong id="n-hours">-</strong><span>최근 시간</span></div></div>
<div class="meta" id="meta"></div>
<div style="margin-top:16px"><button class="runbtn" id="run">⚡ 지금 최신 뉴스 요약하기</button></div>
<p class="status" id="status">누르면 최근 몇 시간 뉴스를 새로 모아 Gemini가 요약해요. 보통 1~3분 걸려요.</p>
<div class="setup" id="setup">
<b style="color:var(--ink)">처음 한 번만: 버튼용 열쇠 만들기</b>
<ol>
<li><a id="patlink" target="_blank" rel="noopener">여기를 눌러 GitHub 열쇠 만들기 화면 열기</a> (로그인 필요)</li>
<li><b>Repository access</b>에서 <b>Only select repositories</b> → <b>hobinslab.github.io</b> 선택</li>
<li>맨 아래 <b>Generate token</b> → 나온 열쇠(github_pat_…) <b>복사</b></li>
<li>아래 칸에 붙여 넣고 저장</li>
</ol>
<input id="tok" type="password" placeholder="github_pat_로 시작하는 열쇠 붙여 넣기" autocomplete="off">
<button class="pillbtn" id="save">저장하고 바로 실행</button>
<p class="small">열쇠는 이 폰 브라우저에만 저장되고 사이트에는 올라가지 않아요. '뉴스 실행' 권한만 있어서 다른 건 못 바꿔요.
홈 화면 앱으로 쓰면 앱 안에서 한 번 더 넣어야 할 수 있어요.</p>
</div>
</header>
<div id="nav"></div>
<div id="notice"></div>
<div id="body"><p class="notice">아직 '지금 뉴스'를 만든 적이 없어요. 위 버튼을 눌러 주세요.</p></div>
<p class="small" style="padding:0 8px">아침 브리핑·속보와는 따로 만드는 화면이에요. 요약은 Gemini 무료 버전만 써요.
<a href="#" id="forget">버튼 열쇠 지우기</a></p>
<footer>%%FOOTER%%</footer>
</div>
<script>
(function(){
var REPO="%%REPO%%", WF="now.yml", KEY="now_gh_token", PEND="now_pending_at", COOL=%%COOLDOWN%%*60000;
var $=function(id){return document.getElementById(id)};
var lastGen=0, timer=null;
$("patlink").href="https://github.com/settings/personal-access-tokens/new?name="+encodeURIComponent("news-now-button")+
  "&description="+encodeURIComponent("hobinslab 지금 뉴스 버튼용 (Actions 실행만)")+"&target_name=hobinslab&expires_in=366&actions=write";
function ago(t){var m=Math.round((Date.now()-t)/60000);if(m<1)return"방금";if(m<60)return m+"분 전";var h=Math.floor(m/60);return h<24?h+"시간 전":Math.floor(h/24)+"일 전"}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function show(d){
  lastGen=Date.parse(d.generated_at)||0;
  $("when").textContent=d.label+" 기준 ("+ago(lastGen)+" 정리)";
  $("n-issues").textContent=d.issues; $("n-outlets").textContent=d.outlets; $("n-hours").textContent=d.hours+"h";
  $("meta").innerHTML=d.ai_used?'<span class="chip">요약 '+esc(d.model_label)+'</span>':'<span class="chip">요약 없음 · 원문 제목 모음</span>';
  var old=Date.now()-lastGen>12*3600000;
  $("notice").innerHTML=(old?'<p class="notice">'+ago(lastGen)+'에 정리한 지난 뉴스예요. 위 버튼을 누르면 새로 정리하고, <a href="./">오늘 아침 브리핑</a>은 여기서 볼 수 있어요.</p>':"")+
    (d.notice?'<p class="notice">'+esc(d.notice)+'</p>':"");
  $("nav").innerHTML=d.nav||""; $("body").innerHTML=d.html||"";
  spy();
}
function spy(){var t=[].slice.call(document.querySelectorAll('nav.tabs a[href^="#"]'));if(!t.length)return;
  function f(){var y=window.scrollY+90,c=t[0];t.forEach(function(a){var s=document.querySelector(a.getAttribute('href'));if(s&&s.offsetTop<=y)c=a});
  t.forEach(function(a){a.classList.toggle('on',a===c)})}
  window.onscroll=f;f();}
function load(){
  return fetch("data/now.json?t="+Date.now(),{cache:"no-store"}).then(function(r){return r.ok?r.json():null})
    .then(function(d){if(d)show(d);return d}).catch(function(){return null});
}
function status(h){$("status").innerHTML=h}
function setBusy(b){$("run").disabled=b;$("run").textContent=b?"⏳ 모으고 요약하는 중…":"⚡ 지금 최신 뉴스 요약하기"}
function wait(since){
  setBusy(true); clearInterval(timer);
  var next=0;
  var tick=function(){
    var s=Math.round((Date.now()-since)/1000);
    status("<b>새 뉴스를 모으고 요약하는 중이에요</b> ("+Math.floor(s/60)+"분 "+(s%60)+"초). 보통 1~3분 걸려요. 이 화면을 닫아도 계속 진행돼요.");
    if(s>=next){next=s+15; load().then(function(d){
      // 방금 전에 만든 게 있으면 서버가 새로 안 만들고 넘어가므로, 그 결과도 '끝남'으로 봄 (안 그러면 10분을 헛기다림)
      if(d&&Date.parse(d.generated_at)>=since-COOL){clearInterval(timer);localStorage.removeItem(PEND);setBusy(false);
        status("✅ <b>방금 새로 정리했어요.</b> 아래로 내려 보세요.");}
    });}
    if(s>600){clearInterval(timer);localStorage.removeItem(PEND);setBusy(false);
      status('⚠️ 10분이 지나도 안 끝났어요. <a href="https://github.com/'+REPO+'/actions/workflows/'+WF+'" target="_blank" rel="noopener">진행 상황 보기</a>');}
  };
  tick(); timer=setInterval(tick,1000);
}
function run(){
  var tok=localStorage.getItem(KEY);
  if(!tok){$("setup").style.display="block";status("버튼을 쓰려면 처음 한 번만 아래 열쇠를 넣어 주세요.");return}
  setBusy(true); status("실행 요청 보내는 중…");
  load().then(function(d){
    var gen=d?Date.parse(d.generated_at):0;
    if(gen&&Date.now()-gen<COOL){setBusy(false);
      status("✅ <b>"+(ago(gen)==="방금"?"방금":ago(gen)+"에")+" 정리한 최신 뉴스예요.</b> 정리한 지 %%COOLDOWN%%분이 지나면 다시 누를 수 있어요.");return}
    request(tok);
  });
}
function request(tok){
  var since=Date.now();
  fetch("https://api.github.com/repos/"+REPO+"/actions/workflows/"+WF+"/dispatches",{method:"POST",
    headers:{"Authorization":"Bearer "+tok,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"},
    body:JSON.stringify({ref:"main"})}).then(function(r){
      if(r.status===204||r.status===200){localStorage.setItem(PEND,String(since));wait(since);return}
      setBusy(false);
      if(r.status===401||r.status===403||r.status===404){$("setup").style.display="block";
        status("⚠️ 열쇠가 안 맞거나 기한이 지났어요 (오류 "+r.status+"). 아래에서 새 열쇠를 넣어 주세요.");}
      else status("⚠️ 실행 요청 실패 (오류 "+r.status+"). 잠시 뒤 다시 눌러 주세요.");
    }).catch(function(){setBusy(false);status("⚠️ 인터넷 연결을 확인하고 다시 눌러 주세요.")});
}
$("run").onclick=run;
$("save").onclick=function(){var v=$("tok").value.trim();if(!v)return;localStorage.setItem(KEY,v);$("tok").value="";$("setup").style.display="none";run()};
$("forget").onclick=function(e){e.preventDefault();localStorage.removeItem(KEY);status("버튼 열쇠를 지웠어요.")};
load().then(function(){var p=+localStorage.getItem(PEND);if(p&&Date.now()-p<600000)wait(p);});
setInterval(function(){if(lastGen)$("when").textContent=$("when").textContent.replace(/\(.*\)/,"("+ago(lastGen)+" 정리)")},60000);
})();
</script>
</body></html>"""


if __name__ == "__main__":
    main()

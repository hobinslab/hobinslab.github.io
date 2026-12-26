"""사이트 디자인 (색·글꼴·카드 모양). 모든 화면이 같이 씁니다."""

# --up / --down: 한국 증권 앱처럼 상승 = 빨강, 하락 = 파랑
CSS = """
html{color-scheme:light}
:root{--ink:#111214;--sub:#4b4f58;--muted:#8b909a;--line:rgba(17,18,20,.07);--card:rgba(255,255,255,.62);
      --card-solid:#fff;--chip:rgba(255,255,255,.7);--up:#d1352b;--upbg:#fde3e0;--down:#1f5fd0;--downbg:#dfeafd;
      --mixbg:#eef0f4;--bg1:#cfe0ff;--bg2:#fff1b8;--bg3:#e6ecff;--shadow:0 10px 30px rgba(40,60,110,.08)}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;min-height:100vh;color:var(--ink);background:var(--bg3);
     font-family:"Pretendard Variable",Pretendard,-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;
     line-height:1.65;letter-spacing:-0.015em;word-break:keep-all;position:relative;overflow-x:hidden}
body:before,body:after{content:"";position:fixed;z-index:-1;border-radius:50%;filter:blur(80px);opacity:.9;pointer-events:none}
body:before{width:70vmax;height:70vmax;left:-25vmax;top:-30vmax;background:var(--bg1)}
body:after{width:60vmax;height:60vmax;right:-25vmax;top:10vmax;background:var(--bg2)}
a{color:inherit}
.wrap{max-width:680px;margin:0 auto;padding:20px 16px 64px}
.card{background:var(--card);backdrop-filter:blur(24px) saturate(140%);-webkit-backdrop-filter:blur(24px) saturate(140%);
      border:1px solid rgba(255,255,255,.55);border-radius:26px;box-shadow:var(--shadow);padding:22px 20px;margin:0 0 14px}
header.hero{padding:26px 22px 22px}
.topline{display:flex;justify-content:space-between;align-items:center;margin-bottom:22px}
.brand{font-weight:800;font-size:15px;letter-spacing:-0.02em}
.brand b{display:inline-grid;place-items:center;width:28px;height:28px;border-radius:10px;background:var(--ink);color:var(--card-solid);
      font-size:13px;margin-right:8px;vertical-align:middle}
.pillbtn{display:inline-block;background:var(--ink);color:var(--card-solid);text-decoration:none;font-size:13px;font-weight:600;
      padding:8px 16px;border-radius:999px}
.date{font-size:14px;color:var(--sub);font-weight:600}
h1{font-size:34px;font-weight:800;line-height:1.2;margin:4px 0 14px;letter-spacing:-0.04em}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:18px 0 14px}
.stat{background:var(--chip);border-radius:18px;padding:12px 14px}
.stat strong{display:block;font-size:26px;font-weight:800;letter-spacing:-0.04em;line-height:1.1}
.stat span{font-size:12px;color:var(--muted);font-weight:600}
.meta{display:flex;flex-wrap:wrap;gap:6px}
.chip{display:inline-block;font-size:12px;font-weight:600;color:var(--sub);background:var(--chip);padding:5px 11px;border-radius:999px}
nav.tabs{position:sticky;top:10px;z-index:5;display:flex;gap:6px;overflow-x:auto;padding:6px;margin:0 0 14px;scrollbar-width:none;
      background:var(--card);backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);border-radius:999px;box-shadow:var(--shadow)}
nav.tabs::-webkit-scrollbar{display:none}
nav.tabs a{flex:none;text-decoration:none;font-size:14px;font-weight:600;color:var(--sub);padding:7px 14px;border-radius:999px;transition:.15s}
nav.tabs a.on,nav.tabs a:hover{background:var(--ink);color:var(--card-solid)}
.notice{font-size:14px;color:var(--sub);background:var(--chip);padding:12px 16px;border-radius:16px;margin:0 0 14px}
section{scroll-margin-top:72px}
h2.sec{display:flex;align-items:center;justify-content:space-between;font-size:20px;font-weight:800;margin:0 0 6px;letter-spacing:-0.03em}
h2.sec small{font-size:12px;font-weight:700;color:var(--muted);background:var(--chip);padding:3px 10px;border-radius:999px;letter-spacing:0}
.top ol{list-style:none;margin:6px 0 0;padding:0;counter-reset:t}
.top li{counter-increment:t;display:grid;grid-template-columns:40px 1fr;gap:0 10px;padding:14px 0;border-top:1px solid var(--line)}
.top li:first-child{border-top:none}
.top li:before{content:counter(t);display:grid;place-items:center;width:34px;height:34px;border-radius:12px;background:var(--ink);
      color:var(--card-solid);font-size:16px;font-weight:800}
.top p{margin:0 0 4px;font-size:16.5px;font-weight:700;line-height:1.5}
.item{padding:18px 0;border-top:1px solid var(--line)}
h2.sec+.item{border-top:none}
.tag{display:inline-block;font-size:11.5px;font-weight:700;color:var(--sub);background:var(--chip);padding:3px 9px;border-radius:999px;margin-bottom:8px}
.item h3{font-size:17.5px;font-weight:800;line-height:1.45;margin:0 0 8px;letter-spacing:-0.03em}
.item ul{list-style:none;margin:0 0 10px;padding:0}
.item li{position:relative;padding-left:14px;margin:0 0 5px;color:var(--sub);font-size:15px}
.item li:before{content:"";position:absolute;left:2px;top:.72em;width:5px;height:5px;border-radius:50%;background:var(--muted)}
.item p.lead{margin:0 0 10px;color:var(--sub);font-size:15px}
.src{display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;font-size:12.5px;color:var(--muted)}
.src a{text-decoration:none;border-bottom:1px solid var(--line)}
.src a:hover{color:var(--ink);border-color:var(--ink)}
.when{font-weight:600;color:var(--sub)}
.count{font-weight:700;color:var(--ink);background:var(--chip);padding:2px 9px;border-radius:999px}
.mstats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0}
.mstats div{border-radius:18px;padding:12px 14px;background:var(--mixbg)}
.mstats .u{background:var(--upbg)} .mstats .d{background:var(--downbg)}
.mstats strong{display:block;font-size:26px;font-weight:800;line-height:1.1;letter-spacing:-0.04em}
.mstats .u strong{color:var(--up)} .mstats .d strong{color:var(--down)}
.mstats span{font-size:12px;font-weight:600;color:var(--sub)}
.market .ov{font-size:16px;font-weight:600;line-height:1.65;margin:4px 0 6px}
.mrow{display:grid;grid-template-columns:56px 1fr;gap:12px;padding:14px 0;border-top:1px solid var(--line)}
.pill{align-self:start;text-align:center;font-size:12px;font-weight:700;padding:4px 0;border-radius:999px;background:var(--mixbg);color:var(--sub)}
.pill.up{background:var(--upbg);color:var(--up)} .pill.down{background:var(--downbg);color:var(--down)}
.mrow p{margin:0 0 4px;font-size:15px}
.mrow .sectors{font-size:12.5px;color:var(--muted)}
.disclaimer{font-size:12px;color:var(--muted);margin:12px 0 0}
.ongo{display:inline-block;font-size:11.5px;font-weight:800;color:#b4570b;background:#fff0d9;padding:3px 9px;border-radius:999px;margin:0 6px 8px 0}
.days .dhint{float:right;font-size:11.5px;font-weight:600;color:var(--muted);margin-top:4px}
.dtabs{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;margin:0 0 10px;clear:both}
.dtabs::-webkit-scrollbar,.dtrack::-webkit-scrollbar{display:none}
.dtabs button{flex:none;border:0;font:inherit;font-size:12.5px;font-weight:800;padding:6px 12px;border-radius:999px;background:var(--chip);color:var(--sub);cursor:pointer}
.dtabs button small{font-size:11px;font-weight:600;margin-left:5px;opacity:.75}
.dtabs .dgap{flex:none;align-self:center;font-size:11.5px;font-weight:600;color:var(--muted);padding:0 4px}
.dtabs button.on{background:var(--ink);color:var(--card-solid)}
.dtrack{display:flex;gap:10px;overflow-x:auto;scroll-snap-type:x mandatory;-webkit-overflow-scrolling:touch;scrollbar-width:none;overscroll-behavior-x:contain}
.dslide{flex:0 0 88%;scroll-snap-align:start;box-sizing:border-box;border-radius:18px;padding:14px 16px;background:var(--chip)}
.dslide.now{background:rgba(255,240,217,.45);border:1px solid #f6dcb4}
.dslide.past h3{font-size:16px}
.dlabel{font-size:11.5px;font-weight:800;color:#b4570b;margin:0 0 6px}
.chg{margin:0 0 10px;font-size:13.5px;font-weight:600;color:#8a4a0f;background:rgba(255,240,217,.6);padding:7px 11px;border-radius:12px}
.mmeta{display:flex;flex-wrap:wrap;gap:4px 8px;font-size:12.5px;color:var(--sub);margin-top:4px}
.mmeta b{font-weight:700;color:var(--ink)}.mmeta .hz{font-weight:700;background:var(--chip);padding:1px 8px;border-radius:999px}
.mrisk{font-size:12.5px;color:var(--muted);margin-top:3px}
.flow{font-size:15px;font-weight:600;background:var(--chip);border-radius:16px;padding:12px 14px;margin:8px 0}
.more{display:inline-block;margin-top:12px;font-size:13px;font-weight:700;text-decoration:none;background:var(--ink);color:var(--card-solid);padding:7px 14px;border-radius:999px}
.qrow{display:grid;grid-template-columns:1fr auto 64px;gap:10px;align-items:center;padding:11px 0;border-top:1px solid var(--line)}
h2.sec+.qrow{border-top:none}
.qrow .nm{font-weight:700;font-size:15px}.qrow .sub{display:block;font-size:11.5px;color:var(--muted);font-weight:600}
.qrow .nm{margin-right:6px}.qrow .off{display:inline-block;padding:2px 8px;border-radius:999px;background:var(--chip);color:var(--muted);font-size:11px;font-weight:700;white-space:nowrap}
.offnote{margin:0 0 10px;font-size:12px;font-weight:600;color:var(--muted)}
.qrow .px{text-align:right;font-weight:800;font-size:15px;letter-spacing:-0.02em}
.qrow .px small{display:block;font-size:12px;font-weight:700}
.qrow .up{color:var(--up)}.qrow .down{color:var(--down)}.qrow .flat{color:var(--muted)}
.picks{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px}
.picks>div{border-radius:18px;padding:12px 14px;background:var(--upbg)}.picks>div.d{background:var(--downbg)}
.picks h3{margin:0 0 6px;font-size:14px;font-weight:800}.picks>div h3{color:var(--up)}.picks>div.d h3{color:var(--down)}
.picks ul{list-style:none;margin:0;padding:0}.picks li{font-size:13.5px;font-weight:700;padding:3px 0}
.picks li span{display:block;font-size:11.5px;font-weight:600;color:var(--sub)}
.usage{font-size:13px}
.usage h2.sec{font-size:16px}
.urow{display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-top:1px solid var(--line)}
.urow span:first-child{color:var(--muted);font-weight:600;flex:none}
.urow span:last-child{text-align:right;color:var(--sub)}
.ulog{list-style:none;margin:0;padding:0}.ulog li{padding:2px 0}
footer{padding:8px 8px 0;font-size:12px;color:var(--muted);line-height:1.7}
.archive ul{padding:0;margin:0}
.archive li{list-style:none;border-top:1px solid var(--line)}
.archive li:first-child{border-top:none}
.archive a{display:block;padding:14px 0;text-decoration:none;font-size:16px;font-weight:700}
@media (max-width:520px){h1{font-size:29px}.stat strong,.mstats strong{font-size:22px}.card{border-radius:22px;padding:20px 18px}}
"""

FONTS = '<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">'

SPY = """<script>(function(){var t=[].slice.call(document.querySelectorAll('nav.tabs a[href^="#"]'));if(!t.length)return;
function f(){var y=window.scrollY+90,c=t[0];t.forEach(function(a){var s=document.querySelector(a.getAttribute('href'));if(s&&s.offsetTop<=y)c=a});
t.forEach(function(a){a.classList.toggle('on',a===c)});}window.addEventListener('scroll',f,{passive:true});f();})();</script>"""

# 대형 이슈 추적: 일차 카드 넘겨 보기 (처음엔 오늘 칸, 일차 버튼 누르면 그 날로, 넘기면 버튼 불 따라감)
DAYS_JS = """<script>(function(){[].forEach.call(document.querySelectorAll('.item.days'),function(a){
var tr=a.querySelector('.dtrack'),bs=[].slice.call(a.querySelectorAll('.dtabs button')),ss=tr.children;
function go(i,sm){tr.scrollTo({left:ss[i].offsetLeft-tr.offsetLeft,behavior:sm?'smooth':'auto'})}
function on(i){bs.forEach(function(b,k){b.classList.toggle('on',k===i)});var b=bs[i];if(b)b.parentNode.scrollLeft=b.offsetLeft-b.parentNode.offsetLeft-40}
bs.forEach(function(b,i){b.onclick=function(){go(i,1);on(i)}});
tr.addEventListener('scroll',function(){var x=tr.scrollLeft,c=0;for(var i=0;i<ss.length;i++)if(ss[i].offsetLeft-tr.offsetLeft<=x+20)c=i;
if(x+tr.clientWidth>=tr.scrollWidth-4)c=ss.length-1;on(c)},{passive:true});
go(ss.length-1,0);});})();</script>"""

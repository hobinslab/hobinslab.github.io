# 🌏 글로벌 팩트 브리핑 (MVP)

매일 아침 7시(한국 시간)에 세계 뉴스를 자동으로 모아 **AI가 사실 중심으로 한국어 요약**하고,
**웹사이트**와 **이메일**로 보내 주는 프로그램입니다. 코딩을 몰라도 아래 순서대로 클릭만 하면 됩니다.

---

## 1. 어떻게 돌아가나요? (큰 그림)

```
 [매일 07:00 GitHub이 자동 실행]
        │
        ▼
 ① 수집   collect.py    나라별 뉴스 RSS에서 '최근 24시간' 기사 제목·소개문·링크만 가져옴
        │                → 같은 기사/비슷한 제목은 합치고 "몇 개 언론사가 보도했는지" 기록
        ▼
 ② 요약   summarize.py  모든 기사를 통째로 AI(제미나이, 무료)에 1번 보내 하나의 브리핑으로 요약
        │                → '오늘 꼭 알아야 할 3가지' + 섹션별 이슈마다 핵심 3줄
        │                → AI는 기사 '번호'만 답하고, 실제 링크는 프로그램이 붙임 (가짜 링크 불가)
        ▼
 ③ 저장   render.py     docs/ 폴더에 웹페이지(HTML)와 데이터(JSON) 저장 → GitHub Pages 웹사이트
        │
        ▼
 ④ 발송   mailer.py     같은 내용을 Gmail로 발송
```

## 2. 폴더 구조

```
world-news-briefing/
├── config.yaml          ← ⭐ 나라·피드·인물·기업·AI 설정. 거의 이 파일만 고치면 됩니다
├── main.py              ← 실행 파일 (①~④를 순서대로 실행)
├── briefing/
│   ├── collect.py       ← ① 수집 + 날짜 필터 + 중복 제거
│   ├── summarize.py     ← ② AI 요약 (프롬프트가 여기 있음)
│   ├── render.py        ← ③ 웹페이지/데이터 만들기
│   └── mailer.py        ← ④ 이메일 보내기
├── docs/                ← 완성된 웹사이트 (자동으로 채워짐)
├── .github/workflows/
│   └── daily.yml        ← 매일 07시 자동 실행 설정
├── requirements.txt     ← 필요한 부품 목록
└── .env.example         ← 내 컴퓨터에서 돌릴 때 쓸 비밀값 양식
```

## 3. 요청하신 기능은 이렇게 구현했어요

| 요청 | 구현 방법 | 위치 |
|---|---|---|
| **당일 필터** | 기사 발행 시각이 '지금부터 24시간 전' 이후인 것만 남김. 발행 시각이 없는 기사는 오늘 것인지 알 수 없어 제외 | `collect.py` `fetch_feed` / `config.yaml` `hours_window` |
| **중복 제거** | ① 주소에서 utm 같은 추적 꼬리표를 지우고 같은 주소면 제거 ② 제목이 85% 이상 비슷하면 한 기사로 합치고 출처만 추가 | `collect.py` `deduplicate` |
| **교차검증** | 합쳐진 기사는 "3개 출처: A, B, C"처럼 AI에게 알려 주고, 공통 사실 중심으로 쓰라고 지시. 화면엔 '복수 출처 / 단일 출처' 배지 표시 | `summarize.py` 프롬프트, `render.py` |
| **원문 링크 유지** | AI는 근거 기사 번호만 답하고, 프로그램이 그 번호의 진짜 링크를 붙임. 근거 링크 없는 요약은 아예 싣지 않음 | `summarize.py` `attach_links` |
| **원문 무단 복제 금지** | 기사 전문을 가져오지 않음. 제목 + 300자 소개문만 AI에 보내고, 저장하는 건 AI 요약과 링크뿐 | `collect.py` `clean_text` |
| **편향 배제** | 논평·감정 표현·추측 금지, 주장은 "누가 ~라고 밝혔다"로, 입력에 없는 내용 추가 금지 | `summarize.py` `SYSTEM_PROMPT` |
| **비용 절감** | 저렴한 `claude-haiku-5-5` 모델, 생각 깊이 `low`, 나라당 1회 호출, 나라당 기사 최대 15개, 소개문 300자 제한, 매 실행마다 비용 표시 | `config.yaml` `llm` |

**예상 비용 (추정):** 3개국 + 인물/기업이면 하루 1센트(약 15원) 미만,
13개국 전부 켜도 한 달 $1(약 1,500원) 안팎으로 예상합니다. 실제 금액은 실행 기록 마지막의 `💰 AI 사용량` 줄에서 확인하세요.

---

## 4. 설치 방법 (처음 한 번만, 약 30분)

### 4-1. GitHub 계정과 저장소 만들기

1. https://github.com 에서 회원가입합니다.
2. 오른쪽 위 **＋** → **New repository** 를 누릅니다.
3. Repository name 에 `world-news-briefing` 입력, **Public** 선택, **Create repository** 클릭.
   - 무료 계정에서 웹사이트(GitHub Pages)를 쓰려면 Public 이어야 해요. API 키 같은 비밀값은 Public 이어도 안전하게 숨겨집니다(4-4 참고).

### 4-2. 파일 올리기

1. 받은 zip 파일의 압축을 풉니다.
2. 저장소 화면에서 **uploading an existing file** 링크(또는 **Add file → Upload files**)를 누릅니다.
3. 압축 푼 폴더 안의 파일과 폴더(`briefing`, `docs`, `config.yaml`, `main.py`, `requirements.txt`, `README.md`, `.env.example`)를 끌어다 놓고 **Commit changes** 를 누릅니다.
4. ⚠️ `.github` 폴더는 이름이 점(.)으로 시작해서 맥/윈도우 탐색기에서 숨겨져 올라가지 않는 경우가 많아요. 그래서 직접 만듭니다:
   - **Add file → Create new file**
   - 파일 이름 칸에 `.github/workflows/daily.yml` 을 그대로 입력 (슬래시를 치면 폴더가 자동으로 생겨요)
   - 압축 푼 폴더에 따로 넣어 둔 `daily.yml`(복사용) 내용을 메모장으로 열어 전부 복사 → 붙여넣기 → **Commit changes**
   - (`.gitignore` 도 같은 방법으로 만들어 두면 좋아요. 필수는 아님)

### 4-3. 비밀값 2가지 준비하기

**① 제미나이 API 키 (무료)**
1. https://aistudio.google.com/apikey 에 구글 계정으로 로그인
2. **API 키 만들기(Create API key)** → 나온 키를 복사해 둡니다.
3. 무료 사용분의 입력 내용은 구글이 서비스 개선에 쓸 수 있어요. (공개 뉴스 제목만 보내므로 문제없음)
4. (선택) Claude를 쓰고 싶으면 `config.yaml` 의 `provider` 를 `claude` 로 바꾸고 `ANTHROPIC_API_KEY` 를 등록하세요.

**② Gmail 앱 비밀번호** (이메일 발송용)
1. Google 계정에 **2단계 인증**이 켜져 있어야 합니다: https://myaccount.google.com/security
2. https://myaccount.google.com/apppasswords 에서 앱 이름에 `news` 입력 → **만들기**
3. 나오는 16자리(예: `abcd efgh ijkl mnop`)를 복사합니다. 평소 Gmail 비밀번호가 아니에요.

### 4-4. GitHub에 비밀값 저장 (Secrets)

저장소의 **Settings → Secrets and variables → Actions → New repository secret** 에서 아래 4개를 하나씩 추가합니다.

| Name (정확히 이대로) | Secret (값) |
|---|---|
| `GEMINI_API_KEY` | 4-3 ①에서 복사한 제미나이 키 |
| `SMTP_USER` | 보내는 Gmail 주소 |
| `SMTP_PASSWORD` | 4-3 ②의 16자리 앱 비밀번호 |
| `EMAIL_TO` | 받을 주소 (여러 명이면 `a@gmail.com,b@naver.com`) |

여기 저장한 값은 저장소가 Public 이어도 남에게 보이지 않습니다.

### 4-5. 첫 실행 (수동 테스트)

1. 저장소 위쪽 **Actions** 탭 → 처음이면 초록 버튼으로 Actions 사용을 허용합니다.
2. 왼쪽 **Daily news briefing** → 오른쪽 **Run workflow** → 초록 **Run workflow**. 오늘 요약이 이미 있으면 그대로 끝나므로, 새로 만들려면 **건너뛰기** 체크를 끄고 실행합니다.
3. 1~3분 뒤 초록 체크 ✅ 가 뜨면 성공. 메일함을 확인하세요.
4. 실행 항목을 눌러 **Make briefing** 단계를 펼치면 나라별로 몇 건 모았는지, AI 비용이 얼마였는지 보입니다.
   - `⚠️ ... 피드를 읽지 못했어요` 가 보이면 그 주소가 막혔거나 바뀐 거예요. `config.yaml` 에서 그 피드를 지우거나 다른 주소로 바꾸면 됩니다.

이후로는 **매일 오전 7시에 자동 실행**됩니다. (GitHub 사정으로 몇 시간씩 늦게 도는 날도 있어요. 늦게 돌아도 이미 올라간 그날 요약은 덮어쓰지 않습니다.)

### 4-6. 웹사이트 켜기 (GitHub Pages)

1. **Settings → Pages**
2. Source: **Deploy from a branch**, Branch: **main**, 폴더: **/docs** → **Save**
3. 1~2분 뒤 `https://내아이디.github.io/world-news-briefing/` 주소로 접속하면 오늘의 브리핑이 보입니다.

---

## 5. 내 컴퓨터에서 돌려보기 (선택)

1. https://www.python.org/downloads/ 에서 Python 설치 (윈도우는 설치 첫 화면에서 **Add python.exe to PATH** 체크!)
2. 압축 푼 폴더에서 터미널(윈도우: 폴더 주소창에 `cmd` 입력 후 엔터 / 맥: 폴더 우클릭 → 폴더에서 새로운 터미널) 열기
3. 아래를 한 줄씩 입력:
   ```
   pip install -r requirements.txt
   python main.py --no-llm --no-email
   ```
   → AI 없이(무료) 수집만 테스트합니다. `docs/index.html` 을 더블클릭하면 결과가 보여요.
4. AI 요약까지 해 보려면 `.env.example` 을 복사해 이름을 `.env` 로 바꾸고 값을 채운 뒤 `python main.py` 실행.
   (`.env` 는 절대 GitHub에 올리지 마세요)

---

## 6. 키워 나가기

- **나라 추가:** `config.yaml` 에서 원하는 나라의 `enabled: false` 를 `true` 로. 13개국 모두 준비돼 있어요.
- **피드 추가:** 나라의 `feeds:` 아래에 `- name: / url:` 두 줄을 복사해 붙이기.
- **인물/기업 추가:** `entities:` 에 `- { name: "샘 올트먼", query: "\"Sam Altman\"" }` 처럼 한 줄 추가.
- **요약 품질이 아쉬우면:** `config.yaml` 의 `effort` 를 `medium` 으로 (비용 조금 증가).
- **실행 시각 변경:** `daily.yml` 의 `cron: "0 22 * * *"` (UTC 기준, 한국 시간 = UTC+9). 예: 오전 6시 → `"0 21 * * *"`.

## 7. 알아 두면 좋은 점

- **Google News RSS** 는 여러 언론사 기사를 한 번에 모아 주어 교차검증에 편하지만, 링크가 news.google.com 을 거쳐 원문으로 이동하고 개인·비상업 용도를 전제로 합니다.
  나중에 **광고/유료 구독으로 상업화**할 때는 언론사 공식 RSS나 정식 뉴스 API로 바꾸는 것을 권장합니다.
- AI 요약은 실수할 수 있어요. 그래서 모든 항목에 원문 링크와 출처 수 배지를 붙였습니다.
- 수집되는 건 제목·소개문뿐이라, 소개문이 짧은 피드는 요약도 짧아집니다.

---

## 속보 감지 (하루에 여러 번, 아침 브리핑과 별개)

- `.github/workflows/breaking.yml` 이 `python breaking.py` 를 실행합니다. 매시 17분·47분으로 예약해 두지만 GitHub 이 자주 건너뛰어서 실제로는 몇 시간에 한 번 돕니다 (한국 07시대는 아침 브리핑 때문에 쉼).
- **판정은 AI 없이** 숫자만 셉니다: 8개 영어권 나라의 Google News 첫 화면 중 7곳 이상 + 언론사 12곳 이상에 같은 사건이 새로 뜨거나,
  한국 언론 30곳 이상이 같은 사건에 [속보]를 달면 속보로 봅니다. 하루 최대 5개. 기준은 `config.yaml` 의 `breaking:` 에서 바꿉니다.
- **요약은 Gemini 무료 API만** 씁니다. Claude 는 절대 쓰지 않습니다 (코드에 Claude 부분이 없고, 워크플로에 Claude 키도 안 넘김).
  Gemini 가 실패하면 제목 + 출처 링크만 보이고, 다음 실행 때 다시 요약을 시도합니다.
- 결과는 `docs/data/breaking.json` 에 저장되고, 사이트 첫 화면 맨 위 '속보' 칸과 'AI 사용 기록'의 '속보 요약' 줄만 바뀝니다. 아침 브리핑 요약은 건드리지 않습니다.

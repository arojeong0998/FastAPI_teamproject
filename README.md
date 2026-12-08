# 구독 매니저

넷플릭스, ChatGPT, 쿠팡 와우처럼 흩어진 정기 구독을 한곳에 모아서, **매달 내가 실제로 내는 돈**을 보여 주는 FastAPI 웹 서비스입니다.
안 쓰는 구독은 알려 주고, 가격이 오르면 기록하고, 예산을 넘으면 경고합니다.

> 파이썬 웹 프로그래밍 팀 프로젝트

## 주요 기능

| 기능 | 설명 |
|---|---|
| 회원가입 / 로그인 | 세션 쿠키 기반 로그인. 비밀번호는 PBKDF2-SHA256(10만 회) + salt로 저장 |
| 구독 등록·수정·삭제 | 서비스 목록에서 고르면 참고 금액·주기·카테고리가 자동 입력 (목록에 없으면 직접 입력). 해지 주소는 목록에 저장된 값을 DB에 함께 저장 |
| 다음 결제일 자동 계산 | 가입일과 결제 주기(월/연)로 다음 결제일과 D-day 계산 (31일 가입 → 2월은 말일) |
| 공유 구독 정산 | 함께 내는 인원 수로 나눠 **인당 월 부담액** 계산 (연결제는 ÷12) |
| 가격 인상 기록 | 금액을 수정하면 이력(`price_history`)이 남고, 처음보다 오르면 대시보드에 알림 |
| 월 예산 | 예산을 넘으면 경고, 남으면 남은 금액 표시 |
| 해지 / 복구 | "해지하러 가기"는 DB에 저장된 해지 페이지로 이동 (주소가 없으면 해지 방법 검색). 해지 처리한 구독은 "해지한 구독"에 모이고, 언제든 다시 구독 가능 |
| 해지 알림 메일 | 구독 추가·수정 때 **해지 예정일**(선택)을 넣으면 그날 내 계정 이메일로 서비스명·금액·해지 페이지 링크가 담긴 메일 발송. 대시보드에 "해지 예정 D-n" 표시 |
| 이번 주 추천 | 각 구독 카드의 **✨ 추천** 버튼 → 그 구독에 맞춘 추천 팝업 (영상: 이번 주 TOP 5 + 포스터, 배달: 메뉴 사진 카드, 생성형 AI: 예시 이미지 + 복사해서 쓰는 이미지 프롬프트, 쇼핑: 혜택 체크리스트, 음악·클라우드·기타: 활용 팁). 팀이 **직접 정리한 발표용 목록**이며, 영상은 순위 고정·나머지는 매주(ISO 주차) 순서가 바뀜 |
| 카테고리별 지출 | 카테고리별 월 지출을 막대로 표시 |
| 데모 계정 | `POST /demo`로 예시 데이터가 들어간 계정을 만들고 로그인 (발표·테스트용, 화면에는 버튼 없음. `/docs`에서 실행 가능) |

## 기술 스택

- **FastAPI** 0.115, **Pydantic** v2 (입력 검증), **Jinja2** (서버 사이드 렌더링)
- **SQLAlchemy** 2.0 ORM, **PostgreSQL** 16 (로컬 개발 시 SQLite)
- **Docker Compose** (웹 + DB, healthcheck)
- **pytest** + FastAPI TestClient (인메모리 SQLite)

## 프로젝트 구조

```
app/
├── main.py              # FastAPI 앱 생성, 미들웨어, 라우터 등록, 시작 시 테이블 생성
├── db.py                # DB 엔진, 세션, get_db 의존성
├── models.py            # SQLAlchemy 모델 (User, Subscription, PriceHistory, JournalEntry)
├── security.py          # 비밀번호 해시·검증
├── billing.py           # 가입일 → 다음 결제일 계산
├── presets.py           # 자주 쓰는 서비스와 참고 가격, 첫 화면 로고 띠 목록(LOGOS)
├── mail.py              # EmailSender(Protocol): ConsoleSender(기본) / SmtpSender, 보내는 이름·로고 첨부
├── emails.py            # 메일 본문(텍스트 + HTML) 만들기 → templates/email/
├── reminders.py         # 해지 알림 대상 찾기·발송(중복 방지)·매일 검사 스케줄러
├── journal/             # 구독 일지: kinds.py(타입 → 양식), migrate.py(예전 일지 옮기기)
├── finder/              # 구독 찾기: search.py(FinderProvider, StaticFinder) + data.json(서비스·작품)
├── recommend/           # 이번 주 추천
│   ├── providers.py     #   RecommendationProvider(Protocol), StaticProvider, TmdbVideoProvider(준비 중)
│   └── data.json        #   추천 데이터 (코드와 분리, 영상 TOP 5는 순위 고정)
├── deps.py              # 공통 의존성(current_user), 화면 렌더링, 오류 메시지
├── schemas/             # Pydantic 스키마 = 입력 검증
│   ├── user.py          #   UserAuth(이메일·비밀번호), BudgetIn
│   ├── subscription.py  #   SubscriptionIn(금액 ≥ 0, 주기 month|year, 날짜, URL …)
│   ├── recommendation.py #  RecGroup, RecItem (추천 API 응답 스키마)
│   ├── finder.py        #   FinderResult, FinderItem (구독 찾기 응답 스키마)
│   └── journal.py       #   일지 타입별 입력 스키마 (OttEntryIn, AiEntryIn, LanguageEntryIn, BasicEntryIn)
├── cruds/               # DB 읽기·쓰기 로직
│   ├── user.py
│   ├── subscription.py  #   가격 이력, 해지/복구, 대시보드 합계 계산
│   └── journal.py       #   내 일지 목록(타입별)·작성·수정·삭제, 요약(평균 별점)
├── routers/             # URL → 함수 연결 (얇게 유지)
│   ├── pages.py         #   /, /demo
│   ├── auth.py          #   /signup, /login, /logout
│   ├── subscription.py  #   /dashboard, /subscriptions…, /budget
│   ├── finder.py        #   /finder (화면), /api/finder (JSON)
│   ├── journal.py       #   /journal… (구독 일지 탭·작성·수정·삭제), /api/journal
│   ├── api.py           #   JSON API: /api/subscriptions/{id}/recommendations 등 (response_model → Swagger)
│   └── reminders.py     #   /reminders/test, /reminders/run (본인 메일 테스트·지금 확인)
├── templates/           # Jinja2 HTML
└── static/           # style.css, recommend.js(카드별 추천 팝업), journal.js(일지 쓰기 팝업), logo.png, favicon, logos/(첫 화면 로고 띠)
tests/                   # pytest (169개, 비동기 테스트 포함)
```

요청 흐름: **router**가 폼 값을 받음 → **schema**(Pydantic)로 검증 → **crud**가 DB 처리 → **template**으로 화면 렌더링.
잘못된 값이 들어오면 400과 함께 폼을 다시 보여 주고, 입력한 값은 유지됩니다.

## ERD

```
users                 subscriptions                 price_history
──────────────        ─────────────────────         ──────────────────
id (PK)          1──N user_id (FK)            1──N  subscription_id (FK)
email (unique)        id (PK)                       id (PK)
password_hash         name, amount                  amount
monthly_budget        cycle (month|year)            changed_at
                      category, status
                      shared_count
                      started_at (가입일)
                      cancel_url
```

## 실행 방법

### Docker Compose (권장)

```bash
docker compose up --build
```

브라우저에서 http://localhost:8000 을 열고 회원가입하면 바로 쓸 수 있습니다. 예시 데이터로 둘러보려면 http://localhost:8000/docs 에서 `POST /demo`를 실행한 뒤 같은 브라우저에서 새로고침하세요.
배포할 때는 `SECRET_KEY` 환경 변수를 꼭 바꿔 주세요. (`SECRET_KEY=... docker compose up`)

### 로컬 (SQLite)

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

`DATABASE_URL`이 없으면 `./dev.db`(SQLite)를 사용합니다. 서버가 시작될 때 테이블을 만들고, 예전 DB라면 `started_at` 컬럼을 추가해 기존 '다음 결제일'을 결제 기준일로 옮깁니다.

## 구독 일지

상단 메뉴의 **구독 일지**(`/journal`)에서 본 작품, 쓴 프롬프트, 배운 표현을 기록합니다. 일지는 구독과 따로 저장되어서 **구독을 해지하거나 삭제해도 남습니다.**

쓰는 방법: **✏️ 새 기록 쓰기** 버튼 → 팝업이 열림 → 팝업 맨 위 드롭다운에서 구독 타입 고르기 → 같은 팝업 안에서 그 타입의 양식으로 바뀜 → 저장하면 팝업이 닫히고 그 타입 탭으로 이동.

- 팝업의 처음 타입은 지금 보고 있는 탭입니다 (전체 탭이면 영상). 서비스 이름은 목록에서 고르거나 직접 입력합니다. 서비스 칸의 ▼는 값이 이미 있어도 그 타입의 전체 목록을 다시 열고, 글자를 치면 그 글자가 든 서비스만 보여 줍니다 (↑↓·Enter·Esc 키도 됨). 구독 타입을 바꾸면 서비스 칸은 비워지고 목록도 새 타입 것으로 바뀝니다. 브라우저 기본 목록(datalist)은 입력값으로 목록을 걸러서 한 번 고르면 다시 고를 수 없기 때문에 직접 만든 목록을 씁니다.
- ✕ · 취소 · Esc · 팝업 바깥 클릭으로 닫힙니다. 휴대폰에서는 전체 화면으로 열리고 내용이 길면 가운데만 스크롤됩니다.
- 입력이 잘못되면 팝업이 열린 채로 오류 문구와 쓴 내용이 남습니다. **수정**도 같은 팝업에 내용이 채워져 열립니다 (타입은 바꿀 수 없음).
- 구현: 양식 4가지를 팝업 안에 모두 그려 두고 고른 타입의 `fieldset`만 보이게 합니다. 나머지는 `disabled`라 제출과 필수 입력 검사에서 빠집니다 (`app/templates/journal_all.html`, `app/static/journal.js`).

| 구독 타입 | 양식 (`kind`) | 적는 칸 | 탭 위 요약 |
|---|---|---|---|
| 영상 | 감상 일지 (`ott`) | 서비스, 본 작품명, 별점(1~5), 감상평, 본 날짜 | 평균 별점 |
| AI | 프롬프트 일지 (`ai`) | 서비스, 제목(60자), 프롬프트, 결과 메모 | |
| 언어 학습 | 표현 노트 (`language`) | 서비스, 표현, 뜻, 예문 | |
| 음악 · 쇼핑·배달 · 클라우드 · 기타 | 메모 (`basic`) | 서비스, 제목, 메모 | |

- 탭은 전체 → 영상 → AI → 언어 학습 → 음악 → 쇼핑·배달 → 클라우드 → 기타 순서이고, 같은 타입의 기록을 서비스 구분 없이 최근 날짜순으로 모아 보여 줍니다. 기록마다 서비스 뱃지(넷플릭스, 디즈니+ …)가 붙습니다.
- 서비스 이름 목록은 내 구독 중 그 타입인 것 → 예전에 쓴 이름 → 구독 찾기 데이터 순서로 추천합니다.
- 기록 카드는 모든 타입이 같은 구조입니다: 서비스 뱃지 → 제목 + 날짜 → 별점·뜻 → 본문. 긴 프롬프트(4줄 이상 또는 160자 초과)는 3줄까지만 보이고 **더 보기**로 펼칩니다.
- DB는 `journals` 테이블 하나입니다. 사용자(`user_id`), 타입(`category`), 양식(`kind`), 서비스 이름(`service`)을 직접 저장하고, 타입마다 다른 칸은 `data`(JSON)에 둡니다. 구독 테이블과는 연결하지 않습니다.
- 입력 검증은 양식마다 Pydantic 스키마를 따로 둡니다 (`app/schemas/journal.py`). 잘못되면 400과 함께 입력값을 유지한 채 다시 보여 줍니다.
- 본인 일지만 보고 고칠 수 있습니다. 남의 일지 번호로 접근하면 목록으로 돌려보냅니다.
- **예전 DB 옮기기**: 구독에 붙어 있던 예전 일지(`journal_entries`)가 있으면 서버가 시작될 때 구독 정보로 사용자·타입·서비스 이름을 채워 `journals`로 한 번 옮깁니다 (`app/journal/migrate.py`). 예전 테이블은 지우지 않습니다.
- 데모 계정에는 영상 3개(넷플릭스 2, 구독하지 않는 디즈니+ 1), AI 2개, 언어 학습 1개가 미리 들어 있습니다.
- JSON: `GET /api/journal?category=영상` (Swagger `/docs`).

## 구독 찾기

상단 메뉴의 **구독 찾기**(`/finder`)에서 하고 싶은 일이나 보고 싶은 작품을 검색하면 맞는 구독 서비스를 보여 줍니다. 로그인하지 않아도 검색할 수 있습니다.

- 예: "영어 공부" → 스픽, 듀오링고 / "오징어 게임" → 넷플릭스 / "사진 백업" → Google One, iCloud+
- 외부 API 없이 팀이 정리한 `app/finder/data.json`(서비스 19개, 작품 19개)에서 찾습니다. 띄어쓰기·대소문자는 무시합니다.
- 순서: 작품 이름 > 서비스 이름 > 목적 키워드 > 카테고리 점수, 같으면 팀 평가가 높은 순, 그다음 싼 순.
- 카드에는 월 참고 가격(기준일 표시)과 **팀 평가** 별점이 나옵니다. 별점은 팀원들이 써 보고 매긴 점수이며 공식 평점이 아닙니다.
- **내 구독에 추가**를 누르면 구독 추가 폼으로 이동합니다. 서비스 목록(presets)에 있으면 그 서비스가 선택되고, 없으면 이름·금액·카테고리가 채워진 상태로 열립니다.
- 같은 결과를 JSON으로: `GET /api/finder?q=영어 공부` (Swagger `/docs`에 스키마 표시).
- 추천과 같은 구조라서 `FinderProvider`(Protocol)를 구현한 다른 클래스를 `get_finder()`에 끼우면 외부 API로 바꿀 수 있습니다.
- 데이터 고치기: `data.json`의 `services`(가격·태그·팀 평가)와 `titles`(작품 → 볼 수 있는 서비스 id)를 수정하면 됩니다.

## 첫 화면 로고 띠

첫 화면 아래쪽에 `presets.py`의 서비스(영상·AI·쇼핑·배달·음악)가 왼쪽에서 오른쪽으로 천천히 흐릅니다. CSS 애니메이션만 쓰고, 마우스를 올리면 멈춥니다. 동작 줄이기 설정이면 멈춘 채 줄바꿈해서 보여 줍니다.

공식 로고는 상표라서 직접 넣지 않았습니다. `app/static/logos/` 에 아래 이름으로 `.png` 또는 `.svg`를 넣으면 자동으로 그 이미지를 씁니다. 파일이 없으면 색 동그라미와 첫 글자가 대신 나옵니다. 정사각형, 64×64 이상, 투명 배경을 권장합니다.

| 서비스 | 파일 이름 |
|---|---|
| 넷플릭스 | `netflix.png` |
| 유튜브 프리미엄 | `youtube-premium.png` |
| 디즈니+ | `disney-plus.png` |
| 티빙 | `tving.png` |
| ChatGPT | `chatgpt.png` |
| Claude | `claude.png` |
| 쿠팡 와우 | `coupang-wow.png` |
| 배민클럽 | `baemin-club.png` |
| 멜론 | `melon.png` |
| 스포티파이 | `spotify.png` |

## 해지 알림 메일 설정

기본값은 **콘솔 모드**라서 메일을 실제로 보내지 않고 서버 로그(`docker compose logs web`)에 출력합니다.
실제 메일을 받으려면:

1. Gmail 계정에서 **2단계 인증**을 켭니다. (Google 계정 → 보안)
2. Google 계정 → 보안 → **앱 비밀번호**에서 16자리 비밀번호를 만듭니다.
3. 프로젝트 폴더에서 `.env.example`을 `.env`로 복사하고 값을 채웁니다. **`.env`는 커밋하지 마세요** (`.gitignore`에 들어 있음).
   ```
   MAIL_BACKEND=smtp
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USER=내주소@gmail.com
   SMTP_PASSWORD=앱비밀번호16자리
   MAIL_FROM="구독 매니저 <내주소@gmail.com>"
   ```
4. `docker compose up --build` → 대시보드의 **해지 알림 메일 → 테스트 메일**로 확인합니다.

### 메일 디자인과 미리보기

- 메일은 **HTML + 텍스트 대체본**(multipart/alternative)으로 보냅니다. HTML을 못 보는 메일 앱에서는 텍스트가 보여요.
- HTML은 Gmail·네이버에서 깨지지 않도록 표(table) 레이아웃 + 인라인 CSS로 만들었고, 로고는 본문에 첨부(`cid:logo`)합니다.
- 보내는 사람은 `구독 매니저 <내주소>`로 표시됩니다 (`MAIL_FROM`에 이름을 적으면 그 이름 사용).
- 서비스 이름 등 사용자가 입력한 값은 Jinja2 autoescape로 이스케이프합니다.
- 템플릿: `app/templates/email/` (`base.html`, `reminder.html`, `_button.html`), 본문 만드는 코드: `app/emails.py`
- 대시보드의 **테스트 메일**은 실제 해지 알림과 같은 양식에 예시 구독(Netflix, 해지 설정일 = 오늘)을 넣어 보냅니다.
- 제목의 조사(을/를)는 받침으로 자동 선택합니다. 영문 이름은 읽는 소리 기준으로 추정해요 (Netflix를, Melon을).
- **보내지 않고 미리보기**: 로그인 후 브라우저에서 `http://localhost:8000/reminders/preview` (해지 알림), `/reminders/preview?kind=test` (테스트 메일). 대시보드 메일 패널의 **자세히**에도 링크가 있어요. 콘솔 모드에서도 됩니다.
- 메일 안의 "대시보드" 링크 주소는 `APP_URL`(기본 `http://localhost:8000`)로 바꿀 수 있어요.

### 메일이 안 올 때

| 증상 | 원인과 해결 |
|---|---|
| 대시보드에 "⚠️ 현재 콘솔 모드", 로그에 `[메일(콘솔 모드) - 실제로 발송되지 않음]` | `.env`가 없거나 `MAIL_BACKEND=smtp`가 아니에요. 아래 "원인"에 빠진 값이 표시돼요 (`SMTP_HOST가 비어 있어요`, `SMTP_PASSWORD가 비어 있어요`) |
| `.env`를 고쳤는데 그대로 | 컨테이너를 다시 만들어야 해요: `docker compose up -d --force-recreate web` |
| 같은 이름이 `.env`에 두 번 | **아래쪽 값이 이겨요.** 빈 `SMTP_PASSWORD=` 줄이 위의 비밀번호를 덮어쓰지 않게 하나만 남기세요 |
| "메일 계정 로그인 실패" | Gmail 일반 비밀번호가 아니라 **앱 비밀번호(16자리)**를 넣었는지, 2단계 인증이 켜져 있는지 확인 |
| "메일 서버에 연결하지 못했어요" | `SMTP_HOST`/`SMTP_PORT` 확인 (Gmail: `smtp.gmail.com` / `587`) |
| 보냈다는데 안 보임 | 스팸함 확인 |

서버가 시작될 때 로그 첫 부분에 `메일: SMTP 모드 · smtp.gmail.com:587 · 내주소@gmail.com`처럼 현재 모드가 찍힙니다(비밀번호는 표시하지 않음).
`docker compose logs web | findstr MAIL_BACKEND` (cmd / PowerShell 모두 가능) 로 확인할 수 있어요.
정상이면 `MAIL_BACKEND=smtp host=smtp.gmail.com:587 ...`, 문제가 있으면 `MAIL_BACKEND=console reason=SMTP_PASSWORD_EMPTY [SMTP_HOST=set ... SMTP_PASSWORD=empty ...]` 처럼 어떤 값이 비었는지 보여요 (값 자체는 출력하지 않음).

동작 방식: 서버가 켜질 때 1번, 이후 `REMINDER_INTERVAL_MINUTES`(기본 1440분 = 하루)마다 "해지 예정일 ≤ 오늘, 아직 알림 안 보냄, 해지 처리 안 함"인 구독을 찾아 메일을 보내고 `cancel_notified_at`에 보낸 시각을 기록합니다(중복 발송 없음). 해지 예정일을 바꾸면 기록이 지워져 새 날짜에 다시 보냅니다. 메일 서버 오류로 실패하면 기록하지 않고 다음 검사 때 다시 시도합니다. 발표 때는 대시보드의 **지금 확인** 버튼으로 바로 실행할 수 있습니다.

## 이번 주 추천 구조

```
카드의 ✨ 추천 버튼 → GET /api/subscriptions/{id}/recommendations   (전체: GET /api/recommendations)
  → Recommender (Depends(get_recommender), 테스트에서 교체 가능)
    → 구독 종류 판별: 서비스 이름 → 카테고리 (video / delivery / ai / shopping / cloud / music / generic)
    → 종류별 RecommendationProvider.recommend(sub, today)
         StaticProvider   : recommend/data.json 데이터. fixed=true(영상 TOP 5)는 적힌 순서 그대로,
                            나머지는 ISO 주차마다 돌려 5개 선택. image 파일이 있으면 URL을 함께 응답
         TmdbVideoProvider: 외부 API 연동 자리 (아직 미구현, 실패 시 해당 구독만 오류로 표시)
```

| 환경 변수 | 기본값 | 설명 |
|---|---|---|
| `MAIL_BACKEND` | `console` | `smtp`로 바꾸면 실제 메일 발송 (위 설정 참고) |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `MAIL_FROM` | 없음 / 587 | SMTP 서버 정보. 587은 STARTTLS, 465는 SSL |
| `REMINDER_INTERVAL_MINUTES` | `1440` | 해지 알림 검사 주기(분) |
| `REMINDER_SCHEDULER` | `on` | `off`면 자동 검사 끔 |
| `RECOMMEND_VIDEO_BACKEND` | `static` | `tmdb`로 바꾸면 영상 추천을 TMDB Provider로 받음 (현재는 "준비 중" 메시지) |
| `TMDB_API_KEY` | 없음 | TMDB 연동 시 사용할 키 |
| `APP_URL` | `http://localhost:8000` | 메일 속 대시보드 링크 주소 |

> 추천 내용은 팀이 **발표용으로 직접 정리한 목록**입니다. 실시간 순위나 실제 인기 집계가 아닙니다. 팝업 하단에도 같은 안내가 표시됩니다.

**포스터 이미지 넣는 법**: `app/static/recommend/` 폴더에 아래 이름으로 저장하면 팝업에 자동으로 나옵니다 (세로 2:3 권장, 예: 400×600). 파일이 없으면 제목 첫 글자가 적힌 민트색 타일이 대신 나옵니다.

| 순위 | 제목 | 파일 이름 |
|---|---|---|
| 1 | 굿파트너2 | `video-1.jpg` |
| 2 | 기프트 | `video-2.jpg` |
| 3 | 100일의 거짓말 | `video-3.jpg` |
| 4 | 푸른길 | `video-4.jpg` |
| 5 | 문무 | `video-5.jpg` |

배달 메뉴 사진은 `delivery-1.jpg`(치킨) ~ `delivery-5.jpg`(마라탕), 640×480(4:3)입니다.
생성형 AI 예시 이미지는 `ai-1.jpg` ~ `ai-5.jpg`(정사각형 권장)이며, 각 파일에 맞는 프롬프트는 `data.json`의 `ai` 항목에 있습니다. 파일이 없으면 대체 타일이 나와요.

제목·순서·설명(`desc`)·이미지 파일 이름은 `app/recommend/data.json`에서 바꿀 수 있습니다. 이미지 저작권은 사용 목적(수업 발표)에 맞게 확인해 주세요.

## 비동기 적용 범위

강의에서 배운 비동기(async/await, httpx.AsyncClient, pytest-asyncio)를 **기다리는 시간이 생기는 곳**에만 적용했습니다. DB 계층은 동기로 두었습니다.

| 영역 | 방식 | 위치 | 이유 |
|---|---|---|---|
| 해지 알림 스케줄러 | `async def` + `asyncio.create_task` + `await asyncio.sleep` | `app/main.py`(lifespan), `app/reminders.py`(reminder_loop) | 서버와 함께 계속 도는 백그라운드 작업. 동기인 DB·SMTP 작업은 `await asyncio.to_thread(...)`로 스레드에서 실행 |
| 추천 JSON API | `async def` 핸들러, Provider 를 `await` | `app/routers/api.py` | 외부 API(TMDB)를 기다리는 동안 다른 요청을 처리. 구독 여러 개의 추천은 `asyncio.gather`로 동시에 생성 |
| 추천 Provider | `async def recommend()` | `app/recommend/providers.py` | `TmdbVideoProvider`는 `httpx.AsyncClient`로 비동기 호출(시간 초과·인증 실패·서버 오류 처리). 정적 Provider는 바로 반환 |
| 비동기 테스트 | `pytest-asyncio` + `httpx.AsyncClient(ASGITransport)` | `tests/test_api_async.py` | async 핸들러를 async 테스트로 검증. TMDB 호출은 `httpx.MockTransport`로 가짜 응답(성공·401·500·시간 초과) |
| DB (SQLAlchemy) | **동기** `Session` | `app/db.py`, `app/cruds/` | 이번 범위에서는 바꾸지 않음. async 핸들러 안에서는 `run_in_threadpool`로 스레드에 넘겨 이벤트 루프가 막히지 않게 함 |
| HTML 화면 라우트 | **동기** `def` | `app/routers/subscription.py` 등 | DB만 쓰는 화면이라 FastAPI가 스레드풀에서 실행. 테스트도 기존 동기 TestClient 사용 |

DB까지 비동기로 바꾸려면 `create_async_engine` + `AsyncSession`(asyncpg/aiosqlite)과 CRUD 전체 수정이 필요해서, 이번에는 적용하지 않았습니다.

## 테스트

```bash
pip install -r requirements-dev.txt
pytest -q
```

테스트는 매번 새 인메모리 SQLite DB를 쓰므로 실제 데이터에 영향이 없습니다. 확인하는 내용:

- 회원가입·로그인·로그아웃, 중복 이메일, 비밀번호 8자 이상, 이메일 대소문자 통일, 비밀번호 해시 저장
- 구독 등록, 인당·월 환산 금액 계산, 가격 변동 이력, 해지·복구·삭제
- 잘못된 입력 거부: 음수 금액, 숫자가 아닌 금액, 없는 결제 주기, 0명, 없는 날짜, `javascript:` 주소
- 다른 사용자의 구독은 수정·삭제할 수 없음
- 예산 초과 경고와 잘못된 예산 입력 처리
- 다음 결제일 계산(월말·윤년·연결제), 예전 DB에 가입일 컬럼 자동 추가
- 서비스 목록 선택 시 이름·카테고리·해지 주소 자동 입력
- 해지 알림: 과거 날짜 거부, 예정일 된 구독만 발송, 한 번만 발송, 날짜 바꾸면 다시 알림, 해지 처리한 구독 제외, 발송 실패 시 다음에 재시도, 남의 구독 제외, SMTP(가짜 smtplib), 메일 HTML(필수 항목·이스케이프·텍스트 대체본·보내는 이름·로고 첨부), 미리보기 페이지
- 이번 주 추천: 카테고리 판별, 주차별 순서 회전, 로그인·소유권 확인, 해지한 구독 제외, 외부 API 실패 시 해당 구독만 오류 표시(dependency_overrides로 가짜 Provider 주입)
- 데모 계정 초기화

## URL 목록

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/` | 소개 페이지 (로그인 상태면 대시보드로 이동) |
| GET/POST | `/signup`, `/login` | 회원가입, 로그인 |
| POST | `/logout` | 로그아웃 |
| POST | `/demo` | 데모 계정 초기화 후 로그인 |
| GET | `/dashboard` | 대시보드 |
| GET | `/finder?q=` | 구독 찾기 (목적·작품으로 검색, 로그인 없이 가능) |
| GET | `/subscriptions/new` | 구독 추가 폼 (`?preset=` 또는 `?name=&amount=&category=`로 미리 채움) |
| POST | `/subscriptions` | 구독 추가 |
| GET | `/subscriptions/{id}/edit` | 구독 수정 폼 (가격 변동 이력 포함) |
| GET | `/journal?tab=&write=` | 구독 일지 (타입별 탭, write=타입 이면 그 양식으로 팝업 열기) |
| POST | `/journal` | 새 기록 |
| GET/POST | `/journal/{id}/edit`, `/journal/{id}` | 기록 수정 |
| POST | `/journal/{id}/delete` | 기록 삭제 |
| POST | `/subscriptions/{id}` | 구독 수정 |
| POST | `/subscriptions/{id}/{use\|cancel\|restore\|delete}` | 사용 기록, 해지, 복구, 삭제 |
| POST | `/budget` | 월 예산 저장 |
| POST | `/reminders/test` | 내 이메일로 테스트 메일 보내기 |
| POST | `/reminders/run` | 해지 알림 검사를 지금 실행 (내 구독만) |
| GET | `/reminders/preview?kind=reminder\|test` | 메일을 보내지 않고 HTML 디자인 미리보기 |
| GET | `/api/finder?q=` | (JSON) 구독 찾기 결과 |
| GET | `/api/journal?category=` | (JSON) 내 일지 목록 |
| GET | `/api/recommendations` | (JSON) 해지하지 않은 내 구독별 이번 주 추천 |
| GET | `/api/subscriptions/{id}/recommendations` | (JSON) 구독 하나의 추천. 남의 구독·해지한 구독은 404 |

API 문서(Swagger UI): http://localhost:8000/docs

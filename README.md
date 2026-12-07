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
├── models.py            # SQLAlchemy 모델 (User, Subscription, PriceHistory)
├── security.py          # 비밀번호 해시·검증
├── billing.py           # 가입일 → 다음 결제일 계산
├── presets.py           # 자주 쓰는 서비스와 참고 가격
├── deps.py              # 공통 의존성(current_user), 화면 렌더링, 오류 메시지
├── schemas/             # Pydantic 스키마 = 입력 검증
│   ├── user.py          #   UserAuth(이메일·비밀번호), BudgetIn
│   └── subscription.py  #   SubscriptionIn(금액 ≥ 0, 주기 month|year, 날짜, URL …)
├── cruds/               # DB 읽기·쓰기 로직
│   ├── user.py
│   └── subscription.py  #   가격 이력, 해지/복구, 대시보드 합계 계산
├── routers/             # URL → 함수 연결 (얇게 유지)
│   ├── pages.py         #   /, /demo
│   ├── auth.py          #   /signup, /login, /logout
│   └── subscription.py  #   /dashboard, /subscriptions…, /budget
├── templates/           # Jinja2 HTML
└── static/style.css
tests/                   # pytest (40개)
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
- 데모 계정 초기화

## URL 목록

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/` | 소개 페이지 (로그인 상태면 대시보드로 이동) |
| GET/POST | `/signup`, `/login` | 회원가입, 로그인 |
| POST | `/logout` | 로그아웃 |
| POST | `/demo` | 데모 계정 초기화 후 로그인 |
| GET | `/dashboard` | 대시보드 |
| GET | `/subscriptions/new` | 구독 추가 폼 |
| POST | `/subscriptions` | 구독 추가 |
| GET | `/subscriptions/{id}/edit` | 구독 수정 폼 (가격 변동 이력 포함) |
| POST | `/subscriptions/{id}` | 구독 수정 |
| POST | `/subscriptions/{id}/{use\|cancel\|restore\|delete}` | 사용 기록, 해지, 복구, 삭제 |
| POST | `/budget` | 월 예산 저장 |

API 문서(Swagger UI): http://localhost:8000/docs

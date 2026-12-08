# 보고서 캡처 목록 (구독 매니저)

> 기준: 1–11장은 `feature/reminders-recommend-ui`, 12–13장(구독 찾기·구독 일지)은 `feature/subscription-journal` 브랜치 (2026-12-08). 캡처는 `feature/subscription-journal`에서 하면 전부 들어 있습니다. 1–11장의 줄 번호는 이후 브랜치에서 조금 달라졌을 수 있으니 찍기 전에 확인하세요.
> **코드를 고치면 줄 번호가 바뀝니다.** 캡처는 코드 수정을 모두 끝낸 뒤에 하세요.
> 강의 장 번호: 3–5 Docker / 6–10 라우터·스키마·검증 / 11–12 DB·ORM / 13 비동기 / 14 테스트. `?`는 장 매핑이 확실하지 않은 항목입니다.
> 각 캡처는 에디터의 줄 번호가 보이게 찍고, 그림 제목(캡션)은 아래 문구를 그대로 써도 됩니다.

## 1. 개요

| # | 파일 | 줄 | 보여 주는 것 | 강의 | 그림 제목 예시 |
|---|---|---|---|---|---|
| 1-1 | `requirements.txt` | 1–8 | 사용 라이브러리와 버전 (FastAPI, SQLAlchemy, Jinja2, httpx …) | 전반 | 그림 1-1. 실행에 필요한 패키지 |
| 1-2 | `requirements-dev.txt` | 1–4 | 테스트용 패키지 (pytest, pytest-asyncio, httpx) | 14 | 그림 1-2. 개발·테스트용 패키지 |
| 1-3 | 폴더 트리 (`README.md`의 "프로젝트 구조" 또는 VS Code 탐색기 화면) | – | app/ 아래 routers·schemas·cruds·models 분리 | 6–10 | 그림 1-3. 프로젝트 폴더 구조 |

## 2. 개발 환경

| # | 파일 | 줄 | 보여 주는 것 | 강의 | 가릴 것 |
|---|---|---|---|---|---|
| 2-1 | `Dockerfile` | 1–7 | 파이썬 이미지, 패키지 설치, uvicorn 실행 | 3–5 | – |
| 2-2 | `docker-compose.yml` | 1–22 | web 서비스, 환경 변수를 `${VAR:-기본값}`으로 .env에서 받기, db 의존 | 3–5 | – (값이 아니라 변수 이름만 있음) |
| 2-3 | `docker-compose.yml` | 23–35 | Postgres 서비스, healthcheck, 볼륨 | 3–5 | – |
| 2-4 | `.env.example` | 1–25 | 설정 항목 예시 (실제 비밀번호 없음) | 3–5 | 실제 `.env`는 절대 캡처하지 않기 |

## 3. 프로젝트 구조 (구독 추가 흐름: router → schema → crud → model)

| # | 파일 | 줄 | 보여 주는 것 | 강의 |
|---|---|---|---|---|
| 3-1 | `app/main.py` | 15–39 | lifespan, 미들웨어, 정적 파일, `include_router`로 라우터 등록 | 6–10 |
| 3-2 | `app/routers/subscription.py` | 21–44 | 폼 값을 받는 의존성 `sub_form`, 스키마 변환 | 6–10 |
| 3-3 | `app/routers/subscription.py` | 71–83 | `POST /subscriptions`: 로그인 확인 → 검증 → CRUD 호출 → 303 리다이렉트 | 6–10 |
| 3-4 | `app/schemas/subscription.py` | 7–29 | `SubscriptionIn` 필드와 범위 제한 | 6–10 |
| 3-5 | `app/cruds/subscription.py` | 10–38 | 목록 조회, 소유권 확인, 생성(가격 이력 함께 저장), 수정 | 11–12 |
| 3-6 | `app/models.py` | 21–48 | `Subscription` 모델과 계산 속성(월 부담액, 다음 결제일) | 11–12 |

## 4. 라우팅과 입력 검증

| # | 파일 | 줄 | 보여 주는 것 | 강의 |
|---|---|---|---|---|
| 4-1 | `app/schemas/user.py` | 1–24 | 이메일 형식, 소문자 통일, **회원가입 비밀번호 8자 이상**(`SignupIn`) | 6–10 |
| 4-2 | `app/schemas/subscription.py` | 30–50 | 가입일 범위, **해지 예정일** 범위, `http(s)`만 허용하는 주소 검증 | 6–10 |
| 4-3 | `app/routers/subscription.py` | 93–109 | 수정할 때 과거 해지일 막기(라우터에서 오늘 날짜와 비교) | 6–10 |
| 4-4 | `app/deps.py` | 19–37 | `Depends(current_user)` 로그인 의존성, PRG(303) 헬퍼 | 6–10 |
| 4-5 | `app/deps.py` | 40–58 | Pydantic 오류 → 한국어 안내 문장 | 6–10 |
| 4-6 | `app/routers/auth.py` | 27–51 | 회원가입·로그인: 스키마 검증, 오류 시 400 | 6–10 |
| 4-7 | `app/schemas/recommendation.py` | 1–24 | API 응답 스키마 (`response_model`에 사용) | 6–10 |
| 4-8 | `app/routers/api.py` | 24–35 | 401 `HTTPException`, 테스트용 `today()` 의존성 | 6–10 |
| 4-9 | **화면** `http://localhost:8000/docs` | – | Swagger: `/api/recommendations` 펼친 화면 (응답 스키마 보이게) | 6–10 |

## 5. DB와 ORM

| # | 파일 | 줄 | 보여 주는 것 | 강의 |
|---|---|---|---|---|
| 5-1 | `app/db.py` | 1–13, 38–41 | 엔진, 세션, `Base`, 요청마다 세션 여는 `get_db` | 11–12 |
| 5-2 | `app/models.py` | 10–38 | User–Subscription 1:N, 가격 이력, `cascade` | 11–12 |
| 5-3 | `app/cruds/subscription.py` | 41–62 | 해지·복구·삭제, 대시보드 합계 계산 | 11–12 |
| 5-4 | `app/cruds/user.py` | 1–32 | 사용자 조회·생성·인증·예산 저장 | 11–12 |
| 5-5 | `app/db.py` | 16–35 | **가입일·해지 예정일 컬럼을 기존 DB에 추가하는 간이 마이그레이션** (Alembic 대신 팀이 직접 만든 방식) | 11–12 ? |

## 6. 비동기

| # | 파일 | 줄 | 보여 주는 것 | 강의식 / 팀 방식 |
|---|---|---|---|---|
| 6-1 | `app/routers/api.py` | 1–8 | 비동기 적용 방식 설명 주석 | – |
| 6-2 | `app/routers/api.py` | 38–71 | `async def` 핸들러, `await` Provider, `asyncio.gather` 동시 처리, `run_in_threadpool`로 동기 DB 분리 | async def·await는 강의식(13). run_in_threadpool·gather 조합은 팀 방식 |
| 6-3 | `app/recommend/providers.py` | 96–135 | `httpx.AsyncClient`로 TMDB 호출, 시간 초과·401·서버 오류 처리 | 강의식(13) |
| 6-4 | `app/recommend/providers.py` | 64–95, 142–151 | `async def recommend` Protocol과 Recommender | 팀 방식 (Provider 구조) |
| 6-5 | `app/main.py` | 15–27 | lifespan에서 `asyncio.create_task`로 스케줄러 시작·종료 | 13 ? (lifespan은 강의 범위인지 확인 필요) |
| 6-6 | `app/reminders.py` | 58–74 | `async def reminder_loop`, `await asyncio.to_thread`(동기 DB·SMTP를 스레드로), `await asyncio.sleep` | 팀 방식 |
| 6-7 | `README.md` "비동기 적용 범위" 표 | – | 비동기/동기 구분과 이유 (DB는 동기로 둠) | – |

> 보고서에는 **DB는 동기 SQLAlchemy 그대로**라는 점을 꼭 같이 적어 주세요. AsyncSession은 적용하지 않았습니다.

## 7. 인증과 보안

| # | 파일 | 줄 | 보여 주는 것 | 강의 | 가릴 것 |
|---|---|---|---|---|---|
| 7-1 | `app/security.py` | 1–14 | PBKDF2 해시 + salt, `compare_digest` | ? | – |
| 7-2 | `app/main.py` | 30–32 | SessionMiddleware (쿠키 세션, SameSite=lax, 7일) | ? | – |
| 7-3 | `app/routers/auth.py` | 27–57 | 로그인 시 세션에 uid 저장, 로그아웃은 POST | 6–10 | – |
| 7-4 | `app/cruds/subscription.py` | 16–19 | **남의 구독 차단**: `get_owned` | 11–12 | – |
| 7-5 | `app/routers/subscription.py` | 112–118 | 모든 수정·삭제가 `get_owned`를 거침 | 6–10 | – |
| 7-6 | `app/emails.py` | 1–20 | 메일 템플릿 autoescape (서비스 이름 등 이스케이프) | ? | – |
| 7-7 | `.gitignore` | 1–6 | `.env` 제외 | 3–5 | – |
| 7-8 | `docker-compose.yml` | 8–19 | 비밀값은 compose에 쓰지 않고 `.env`에서 주입 | 3–5 | – |

## 8. 테스트

| # | 파일 | 줄 | 보여 주는 것 | 강의 |
|---|---|---|---|---|
| 8-1 | `tests/conftest.py` | 1–41 | 인메모리 SQLite, `dependency_overrides[get_db]`, TestClient, 로그인 픽스처 | 14 |
| 8-2 | `tests/test_subscription.py` | 82–94 | 동기 테스트 예: 남의 구독은 수정·삭제 불가 | 14 |
| 8-3 | `tests/test_auth.py` | 67–74, 94–101 | 비밀번호 8자 검증, 해시 저장 확인 | 14 |
| 8-4 | `pytest.ini` | 1–5 | `asyncio_mode = auto` | 14 |
| 8-5 | `tests/test_api_async.py` | 1–42 | 비동기 픽스처: `httpx.AsyncClient(ASGITransport)` | 13·14 |
| 8-6 | `tests/test_api_async.py` | 61–86 | 비동기 테스트: Provider 2개가 동시에 실행되는지 시간으로 확인 | 13·14 |
| 8-7 | `tests/test_api_async.py` | 127–162 | `httpx.MockTransport`로 TMDB 성공·401·500·시간 초과 | 13·14 |
| 8-8 | `tests/test_reminders.py` | 15–21, 179–210 | 가짜 메일 발송기를 `dependency_overrides`로 주입 | 14 |
| 8-9 | **화면** cmd에서 `pytest -v` | – | 마지막 줄 `176 passed` 보이게 | 14 |

## 9. 확장 구현

| # | 파일 | 줄 | 보여 주는 것 |
|---|---|---|---|
| 9-1 | `app/mail.py` | 28–54 | `EmailSender` Protocol, `ConsoleSender` |
| 9-2 | `app/mail.py` | 56–114 | HTML+텍스트 메일 만들기, 로고 첨부, `SmtpSender` (587 STARTTLS / 465 SSL) |
| 9-3 | `app/mail.py` | 115–133 | 환경 변수로 발송 방식 고르기, Gmail 주소면 서버 자동 설정 |
| 9-4 | `app/emails.py` | 55–87 | 해지 알림 메일 내용 (D-day, 조사 을/를 자동) |
| 9-5 | `app/templates/email/reminder.html` | 1–28 | 메일 HTML (표 레이아웃 + 인라인 CSS) |
| 9-6 | `app/reminders.py` | 17–55 | 보낼 구독 찾기, 한 번만 발송, 실패 시 다음에 재시도 |
| 9-7 | `app/recommend/providers.py` | 20–62 | 구독 종류 판별, 주차별 순서 회전 |
| 9-8 | `app/recommend/data.json` | 영상·배달 부분 | 추천 데이터를 코드와 분리 (JSON) |

## 10. 트러블슈팅

| # | 파일 | 줄 | 겪은 문제 → 해결 |
|---|---|---|---|
| 10-1 | `app/mail.py` | 169–188 | 메일이 안 옴 → 시작 로그에 `MAIL_BACKEND=…`와 각 값의 set/empty 표시 (원인: `.env`에 같은 변수가 두 번, 아래쪽 빈 값이 이김) |
| 10-2 | `README.md` "메일이 안 올 때" 표 | – | 증상별 원인·해결 정리 |
| 10-3 | `app/deps.py` | 14–16 | CSS를 고쳐도 화면이 그대로 → `style.css?v=수정시각`으로 캐시 무효화 |
| 10-4 | `app/templates/base.html` | 8 | 위 `?v=` 사용 위치 |
| 10-5 | `app/mail.py` | 134–153 | SMTP 오류를 한국어로 안내 (앱 비밀번호 등) |

## 11. 한계와 향후 과제

| # | 파일 | 줄 | 내용 |
|---|---|---|---|
| 11-1 | `app/recommend/providers.py` | 96–135 | TMDB 연동 코드는 있지만 **실제 API 키로는 확인하지 않음** (테스트는 가짜 응답) |
| 11-2 | `app/recommend/providers.py` | 154–161 | `RECOMMEND_VIDEO_BACKEND`로 static/tmdb 전환 (기본은 팀이 정리한 목록) |
| 11-3 | `app/db.py` | 1–9 | DB는 동기 세션. AsyncSession 전환은 향후 과제 |
| 11-4 | `app/db.py` | 16–35 | Alembic 대신 간이 마이그레이션 → 실제 운영이면 Alembic 필요 |

## 12. 추가 기능: 구독 찾기

| # | 파일 | 줄 | 보여 주는 것 | 강의 |
|---|---|---|---|---|
| 12-1 | `app/finder/data.json` | 앞부분 | 서비스(가격·카테고리·목적 태그)와 작품 → 서비스 데이터를 코드와 분리 | – |
| 12-2 | `app/finder/search.py` | 24–53 | 검색어 정규화(대소문자·공백 무시), 조사 을/를, 구독 추가 링크 만들기 | – |
| 12-3 | `app/finder/search.py` | 55–120 | `FinderProvider` Protocol과 `async def search`: 작품명 → 서비스 이름 → 목적 태그 순 점수 매기기 | 13 · 팀 방식 |
| 12-4 | `app/finder/search.py` | 121–128 | `get_finder` 의존성 (테스트에서 바꿔 끼울 수 있게) | 6–10 |
| 12-5 | `app/routers/finder.py` | 17–30 | `GET /api/finder`(`response_model`)와 `/finder` 화면, `Depends(get_finder)` | 6–10 |
| 12-6 | `tests/test_finder.py` | 52–75 | 목적("영어 공부")·작품("오징어 게임")·별칭 검색 테스트 | 14 |
| 12-7 | `tests/test_finder.py` | 108–121 | `dependency_overrides`로 가짜 Finder 주입 | 14 |

## 13. 추가 기능: 구독 일지

| # | 파일 | 줄 | 보여 주는 것 | 강의 |
|---|---|---|---|---|
| 13-1 | `app/models.py` | 67–86 | `JournalEntry`: 구독이 아니라 **사용자에 연결**, 타입마다 다른 칸은 JSON `data` | 11–12 |
| 13-2 | `app/journal/kinds.py` | 1–34 | 구독 타입 → 양식 4가지(감상·프롬프트·표현·메모), 탭 순서 | – |
| 13-3 | `app/schemas/journal.py` | 12–79 | 양식별 Pydantic 스키마 (별점 1~5, 미래 날짜 금지, 빈 칸 → None) | 6–10 |
| 13-4 | `app/schemas/journal.py` | 87–90 | `parse_entry`: 타입에 맞는 스키마 고르기 | 6–10 |
| 13-5 | `app/routers/journal.py` | 28–31 | `async def form_data`: 폼 전체를 dict로 받는 의존성 | 6–10 · 13 |
| 13-6 | `app/routers/journal.py` | 94–109 | `POST /journal`: 타입 확인 → 검증 → 실패 시 400 + 입력 유지 → 303 | 6–10 |
| 13-7 | `app/cruds/journal.py` | 11–48 | 타입별 목록·개수, **본인 기록만** 조회(`get_entry`), 작성·수정 | 11–12 |
| 13-8 | `app/journal/migrate.py` | 1–39 | 예전 구독별 일지 → 새 테이블로 한 번 옮기기 (예전 테이블은 지우지 않음) | 11–12 ? |
| 13-9 | `app/templates/journal_all.html` | 12–80 | 새 기록 쓰기 팝업: 드롭다운으로 타입 선택, 양식 4개 중 하나만 `disabled` 해제 | – |
| 13-10 | `app/static/journal.js` | 1–60 | 팝업 열기·닫기(✕·취소·Esc·바깥), 타입 바꾸면 양식 전환·서비스 칸 비우기 | – |
| 13-11 | `tests/test_journal.py` | 284–312 | 구독을 지워도 일지 유지, 남의 일지 차단 | 14 |
| 13-12 | `tests/test_journal.py` | 373–397 | 예전 DB 옮기기 테스트 | 14 |

## 트러블슈팅 추가

| # | 파일 | 줄 | 겪은 문제 → 해결 |
|---|---|---|---|
| 10-6 | `app/models.py` | 67–86 | 구독을 삭제하면 일지도 같이 지워짐 → 일지를 구독이 아닌 사용자에 연결하고 서비스 이름을 직접 저장 |
| 10-7 | `app/static/journal.js` | 39–110 | 서비스를 한 번 고르면 ▼를 눌러도 그 값만 보임(브라우저 datalist가 입력값으로 거름) → 목록을 직접 그려 항상 전체 목록 표시 |

## 화면 캡처 (코드 아님)

| # | 화면 | 주소 / 방법 | 가릴 것 |
|---|---|---|---|
| S-1 | Swagger 문서 | `http://localhost:8000/docs` → `/api/recommendations` 펼치기 | – |
| S-2 | 첫 화면 + 오프닝 영상 | `http://localhost:8000/` | – |
| S-3 | 회원가입 오류 (8자 미만) | `/signup`에서 짧은 비밀번호 | – |
| S-4 | 대시보드 | 로그인 후 `/dashboard` | 이메일 주소 |
| S-5 | 추천 팝업 (영상·배달·AI 각각) | 구독 카드의 ✨ 추천 | – |
| S-6 | 받은 해지 알림 메일 | Gmail | 받는/보내는 이메일 주소 |
| S-7 | 서버 시작 로그 | `docker compose logs web \| findstr MAIL_BACKEND` | 이메일 주소 |
| S-8 | 테스트 실행 결과 | `pytest -v` | – |
| S-9 | 구독 찾기 | `/finder?q=영어 공부`, `/finder?q=오징어 게임` | – |
| S-10 | 구독 일지 탭 (영상·AI) | `/journal?tab=영상`, `/journal?tab=AI` | 이메일 주소 |
| S-11 | 일지 쓰기 팝업 (타입 드롭다운, 서비스 목록 펼친 상태) | `/journal` → ✏️ 새 기록 쓰기 | – |
| S-12 | 일지 입력 오류 (팝업이 열린 채 오류 문구) | 별점 없이 기록하기 | – |

**가릴 것 공통:** 실제 `.env` 파일은 캡처하지 않기. 화면·로그에 보이는 개인 이메일 주소는 가리기.

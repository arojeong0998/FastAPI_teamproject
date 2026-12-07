from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..cruds import user as user_crud
from ..db import get_db
from ..deps import current_user, go, page
from ..models import JournalEntry, PriceHistory, Subscription, User
from ..billing import add_months
from ..presets import PRESETS, logo_items
from ..security import hash_pw

router = APIRouter(tags=["pages"])

DEMO_EMAIL = "demo@demo.com"
# (이름, 금액, 주기, 카테고리, 인원, 다음결제 D+, 이전금액) — 해지 주소는 presets.py 값을 사용
DEMO_ROWS = [
    ("넷플릭스", 17000, "month", "영상", 4, 6, 13500),
    ("티빙", 9500, "month", "영상", 1, 12, None),
    ("ChatGPT", 29000, "month", "AI", 1, 20, 27000),
    ("쿠팡 와우", 7890, "month", "쇼핑·배달", 1, 9, None),
    ("멜론", 10900, "month", "음악", 1, 3, None),
]

# 시연용 구독 일지: (타입, 대표 제목, 며칠 전, 타입별 data)
DEMO_JOURNAL = {
    "넷플릭스": [
        ("ott", "폭싹 속았수다", 2, {"rating": 5, "review": "가족이랑 같이 보다가 다 같이 울었다."}),
        ("ott", "흑백요리사", 9, {"rating": 4, "review": "요리 예능인데 서바이벌 긴장감이 대단함."}),
    ],
    "ChatGPT": [
        ("ai", "회의록을 결론부터 3줄로 요약해 줘", 1,
         {"prompt": "회의록을 결론부터 3줄로 요약해 줘\n할 일은 담당자와 마감일을 표로", "tags": ["요약", "업무"],
          "result": "표로 달라고 하니 바로 공유하기 좋았다."}),
    ],
}

@router.get("/favicon.ico", include_in_schema=False)
def favicon():
    # 브라우저가 기본으로 /favicon.ico 를 찾기 때문에 루트 경로에서도 제공
    return FileResponse("app/static/favicon.ico")


HERO_VIDEO = Path("app/static/hero.mp4")


@router.get("/")
def index(request: Request, user: User | None = Depends(current_user)):
    # 오프닝 영상 파일이 없으면 영상 영역 없이 글자만 보여 줌
    return go("/dashboard") if user else page(request, "index.html", None,
                                                has_video=HERO_VIDEO.exists(), logos=logo_items())


@router.post("/demo")
def demo(request: Request, s: Session = Depends(get_db)):
    """데모 계정을 매번 새로 만든다 → 발표 때 몇 번이고 같은 화면으로 시연 가능."""
    old = user_crud.get_by_email(s, DEMO_EMAIL)
    if old:
        user_crud.delete_user(s, old)
    user = User(email=DEMO_EMAIL, password_hash=hash_pw("demo1234"), monthly_budget=50000)
    s.add(user)
    s.flush()
    t = date.today()
    for name, amt, cyc, cat, n, nb, prev in DEMO_ROWS:
        sub = Subscription(user_id=user.id, name=name, amount=amt, cycle=cyc, category=cat,
                           shared_count=n,
                           # 다음 결제일이 D+nb가 되도록, 그 날짜에서 한 주기(또는 몇 달) 전으로 가입일을 잡음
                           started_at=add_months(t + timedelta(days=nb), -12 if cyc == "year" else -6),
                           cancel_url=PRESETS[name]["cancel_url"])
        if prev:
            sub.history.append(PriceHistory(amount=prev,
                                            changed_at=datetime.now() - timedelta(days=120)))
        sub.history.append(PriceHistory(amount=amt))
        for kind, title, days_ago, data in DEMO_JOURNAL.get(name, []):
            sub.journal.append(JournalEntry(kind=kind, title=title, data=data,
                                            entry_date=t - timedelta(days=days_ago)))
        s.add(sub)
    s.commit()
    request.session["uid"] = user.id
    return go("/dashboard")

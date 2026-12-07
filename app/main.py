import hashlib, hmac, os, secrets
from datetime import date
from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from starlette.middleware.sessions import SessionMiddleware
from .db import Base, Session, engine
from .models import PriceHistory, Subscription, User
from datetime import date, datetime, timedelta

app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", "dev-secret"))
app.mount("/static", StaticFiles(directory="app/static"), name="static")
tpl = Jinja2Templates(directory="app/templates")
Base.metadata.create_all(engine)


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 100_000).hex()


def go(url):
    return RedirectResponse(url, 303)


def get_db():
    with Session() as s:
        yield s


def current_user(request: Request, s=Depends(get_db)):
    uid = request.session.get("uid")
    return s.get(User, uid) if uid else None


def page(request, name, user, **ctx):
    return tpl.TemplateResponse(request, name, {"user": user, "today": date.today(), **ctx})


def auth_page(request, error=None):
    mode = "signup" if request.url.path == "/signup" else "login"
    return page(request, "auth.html", None, mode=mode, error=error)


@app.get("/")
def index(request: Request, user=Depends(current_user)):
    return go("/dashboard") if user else page(request, "index.html", None)


@app.get("/signup")
def signup_form(request: Request):
    return auth_page(request)


@app.get("/login")
def login_form(request: Request):
    return auth_page(request)


@app.post("/signup")
def signup(request: Request, email: str = Form(...), password: str = Form(...), s=Depends(get_db)):
    if s.scalar(select(User).where(User.email == email)):
        return auth_page(request, "이미 가입된 이메일이에요.")
    user = User(email=email, password_hash=hash_pw(password))
    s.add(user)
    s.commit()
    request.session["uid"] = user.id
    return go("/dashboard")


@app.post("/login")
def login(request: Request, email: str = Form(...), password: str = Form(...), s=Depends(get_db)):
    user = s.scalar(select(User).where(User.email == email))
    if not user or not hmac.compare_digest(hash_pw(password, user.password_hash.split("$")[0]), user.password_hash):
        return auth_page(request, "이메일 또는 비밀번호가 맞지 않아요.")
    request.session["uid"] = user.id
    return go("/dashboard")


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return go("/")


@app.get("/dashboard")
def dashboard(request: Request, user=Depends(current_user), s=Depends(get_db)):
    if not user:
        return go("/login")
    subs = s.scalars(select(Subscription).where(
        Subscription.user_id == user.id, Subscription.status == "active")).all()
    subs.sort(key=lambda x: x.next_billing_date or date.max)
    total = sum(x.monthly_share for x in subs)
    cats = {}
    for x in subs:
        cats[x.category] = cats.get(x.category, 0) + x.monthly_share
    return page(request, "dashboard.html", user, subs=subs, total=total, cats=cats,
                unused=[x for x in subs if (date.today() - x.last_used_at).days >= user.unused_alert_days],
                raised=[x for x in subs if x.price_change > 0],
                over=user.monthly_budget is not None and total > user.monthly_budget)


def sub_form(name: str = Form(...), amount: int = Form(...), cycle: str = Form("month"),
             category: str = Form("기타"), shared_count: int = Form(1),
             next_billing_date: str = Form(""), cancel_url: str = Form("")):
    url = cancel_url.strip()
    return dict(name=name.strip(), amount=amount, cycle=cycle, category=category,
                shared_count=max(shared_count, 1),
                next_billing_date=date.fromisoformat(next_billing_date) if next_billing_date else None,
                cancel_url=url if url.startswith(("http://", "https://")) else None)


def owned(s, user, sid):
    sub = s.get(Subscription, sid)
    return sub if sub and user and sub.user_id == user.id else None


@app.get("/subscriptions/new")
def new_form(request: Request, user=Depends(current_user)):
    return page(request, "form.html", user, sub=None) if user else go("/login")


@app.post("/subscriptions")
def create(data=Depends(sub_form), user=Depends(current_user), s=Depends(get_db)):
    if not user:
        return go("/login")
    sub = Subscription(user_id=user.id, **data)
    sub.history.append(PriceHistory(amount=data["amount"]))
    s.add(sub)
    s.commit()
    return go("/dashboard")


@app.get("/subscriptions/{sid}/edit")
def edit_form(sid: int, request: Request, user=Depends(current_user), s=Depends(get_db)):
    sub = owned(s, user, sid)
    return page(request, "form.html", user, sub=sub) if sub else go("/dashboard")


@app.post("/subscriptions/{sid}")
def update(sid: int, data=Depends(sub_form), user=Depends(current_user), s=Depends(get_db)):
    sub = owned(s, user, sid)
    if sub:
        if data["amount"] != sub.amount:
            sub.history.append(PriceHistory(amount=data["amount"]))
        for k, v in data.items():
            setattr(sub, k, v)
        s.commit()
    return go("/dashboard")


@app.post("/subscriptions/{sid}/{action}")
def act(sid: int, action: str, user=Depends(current_user), s=Depends(get_db)):
    sub = owned(s, user, sid)
    if sub:
        if action == "use":
            sub.last_used_at = date.today()
        elif action == "cancel":
            sub.status = "canceled"
        elif action == "delete":
            s.delete(sub)
        s.commit()
    return go("/dashboard")


@app.post("/budget")
def budget(monthly_budget: str = Form(""), user=Depends(current_user), s=Depends(get_db)):
    if user:
        user.monthly_budget = int(monthly_budget) if monthly_budget else None
        s.commit()
    return go("/dashboard")

@app.get("/demo")
def demo(request: Request, s=Depends(get_db)):
    email = "demo@demo.com"
    old = s.scalar(select(User).where(User.email == email))
    if old:  # 다시 누를 때마다 초기화 → 시연 반복 가능
        for sub in s.scalars(select(Subscription).where(Subscription.user_id == old.id)).all():
            s.delete(sub)
        s.delete(old)
        s.commit()
    user = User(email=email, password_hash=hash_pw("demo1234"), monthly_budget=50000)
    s.add(user)
    s.flush()
    t = date.today()
    # (이름, 금액, 주기, 카테고리, 인원, 다음결제 D+, 마지막사용 N일 전, 해지URL, 이전금액)
    rows = [
        ("넷플릭스", 17000, "month", "영상", 4, 6, 3, "https://www.netflix.com/cancelplan", 13500),
        ("티빙", 9900, "month", "영상", 1, 12, 41, "https://www.tving.com", None),
        ("ChatGPT", 29000, "month", "AI", 1, 20, 1, "https://chatgpt.com", 27000),
        ("쿠팡 와우", 59880, "year", "쇼핑·배달", 1, 90, 2, "https://www.coupang.com", None),
        ("멜론", 10900, "month", "음악", 1, 3, 2, None, None),
    ]
    for name, amt, cyc, cat, n, nb, ago, url, prev in rows:
        sub = Subscription(user_id=user.id, name=name, amount=amt, cycle=cyc, category=cat,
                           shared_count=n, next_billing_date=t + timedelta(days=nb),
                           last_used_at=t - timedelta(days=ago), cancel_url=url)
        if prev:
            sub.history.append(PriceHistory(amount=prev, changed_at=datetime.now() - timedelta(days=120)))
        sub.history.append(PriceHistory(amount=amt))
        s.add(sub)
    s.commit()
    request.session["uid"] = user.id
    return go("/dashboard")
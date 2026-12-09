import os
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Form, Query, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..cruds import subscription as sub_crud
from ..cruds import user as user_crud
from ..db import get_db
from ..deps import current_user, error_message, flash, go, page
from ..models import User
from ..mail import EmailSender, get_mail_sender
from ..presets import PRESETS, grouped
from ..schemas.subscription import SubscriptionIn
from ..schemas.user import BudgetIn

router = APIRouter(tags=["subscriptions"])


def show_reminder_panel() -> bool:
    """대시보드의 '해지 알림 메일' 패널을 보여줄지.

    SHOW_REMINDER_PANEL=on/off 로 직접 정할 수 있고, 안 정하면
    Render 배포(Render가 자동으로 RENDER=true 를 넣어줌)에서는 숨기고 로컬에서는 보여줘요.
    """
    value = (os.getenv("SHOW_REMINDER_PANEL") or "").strip().lower()
    if value:
        return value in ("1", "true", "on", "yes")
    return (os.getenv("RENDER") or "").strip().lower() != "true"


def sub_form(preset: str = Form(""), name: str = Form(""), amount: str = Form(""),
             cycle: str = Form("month"), category: str = Form(""), shared_count: str = Form("1"),
             started_at: str = Form(""), cancel_on: str = Form("")) -> dict:
    """폼 값은 문자열 그대로 받고, 검증은 SubscriptionIn(Pydantic)에 맡긴다.
    해지 페이지 주소는 사용자가 입력하지 않고, 서비스 목록(presets.py)에 저장된 값을 쓴다."""
    p = PRESETS.get(preset)
    if p:
        name = preset
        category = category or p["category"]
    return dict(preset=preset, name=name, amount=amount, cycle=cycle, category=category,
                shared_count=shared_count, started_at=started_at, cancel_on=cancel_on,
                cancel_url=(p["cancel_url"] or "") if p else "")


PAST_CANCEL_MSG = "해지 예정일은 오늘 이후 날짜로 골라 주세요."


def to_schema(raw: dict) -> SubscriptionIn:
    return SubscriptionIn(**{k: v for k, v in raw.items() if k != "preset"})


def form_page(request: Request, user: User, sub=None, form=None, error=None, status_code=200):
    return page(request, "form.html", user, status_code=status_code, sub=sub, form=form,
                error=error, presets=PRESETS, groups=grouped(), today_iso=date.today().isoformat())


@router.get("/dashboard")
def dashboard(request: Request, user: User | None = Depends(current_user),
              s: Session = Depends(get_db), sender: EmailSender = Depends(get_mail_sender)):
    if not user:
        return go("/login")
    subs = sub_crud.list_by_status(s, user, "active")
    canceled = sub_crud.list_by_status(s, user, "canceled")
    return page(request, "dashboard.html", user, subs=subs, canceled=canceled,
                mail_backend=sender.backend, mail_desc=sender.describe(),
                mail_problem=getattr(sender, "problem", None),
                mail_provider=getattr(sender, "provider", ""),
                show_mail_panel=show_reminder_panel(),
                **sub_crud.summarize(user, subs))


@router.get("/subscriptions/new")
def new_form(request: Request, preset: str | None = None,
             name: str | None = Query(None, max_length=50),
             amount: int | None = Query(None, ge=0, le=10_000_000),
             category: str | None = Query(None, max_length=20),
             user: User | None = Depends(current_user)):
    if not user:
        return go("/login")
    # 대시보드의 "자주 쓰는 서비스" 버튼으로 들어오면 그 서비스를 미리 선택해 둔다.
    form = {"preset": preset, "shared_count": 1, **PRESETS[preset]} if preset in PRESETS else None
    # 구독 찾기에서 목록에 없는 서비스로 들어오면 '직접 입력'에 이름·금액·카테고리를 채워 둔다.
    if form is None and name:
        form = {"preset": "", "name": name, "amount": amount, "category": category or "",
                "cycle": "month", "shared_count": 1}
    return form_page(request, user, form=form)


@router.post("/subscriptions")
def create(request: Request, raw: dict = Depends(sub_form),
           user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    if not user:
        return go("/login")
    try:
        data = to_schema(raw)
    except ValidationError as e:
        return form_page(request, user, form=raw, error=error_message(e), status_code=400)
    if data.cancel_on and data.cancel_on < date.today():
        return form_page(request, user, form=raw, error=PAST_CANCEL_MSG, status_code=400)
    sub_crud.create_subscription(s, user, data)
    return go("/dashboard")


@router.get("/subscriptions/{sid}/edit")
def edit_form(sid: int, request: Request, user: User | None = Depends(current_user),
              s: Session = Depends(get_db)):
    sub = sub_crud.get_owned(s, user, sid)
    return form_page(request, user, sub=sub) if sub else go("/dashboard")


@router.post("/subscriptions/{sid}")
def update(sid: int, request: Request, raw: dict = Depends(sub_form),
           user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    sub = sub_crud.get_owned(s, user, sid)
    if not sub:
        return go("/dashboard")
    if not raw["preset"] and raw["name"].strip() == sub.name:
        raw["cancel_url"] = sub.cancel_url or ""   # 직접 입력 서비스는 예전에 저장된 주소 유지
    try:
        data = to_schema(raw)
    except ValidationError as e:
        return form_page(request, user, sub=sub, form=raw, error=error_message(e), status_code=400)
    # 해지 예정일을 '바꿀 때'만 과거 날짜를 막는다 (이미 알림이 간 예전 날짜는 그대로 둘 수 있게)
    if data.cancel_on and data.cancel_on != sub.cancel_on and data.cancel_on < date.today():
        return form_page(request, user, sub=sub, form=raw, error=PAST_CANCEL_MSG, status_code=400)
    sub_crud.update_subscription(s, sub, data)
    return go("/dashboard")


@router.post("/subscriptions/{sid}/{action}")
def act(sid: int, action: Literal["cancel", "restore", "delete"],
        user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    sub = sub_crud.get_owned(s, user, sid)
    if sub:
        sub_crud.apply_action(s, sub, action)
    return go("/dashboard")


@router.post("/budget")
def budget(request: Request, monthly_budget: str = Form(""),
           user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    if not user:
        return go("/login")
    try:
        data = BudgetIn(monthly_budget=monthly_budget)
    except ValidationError:
        flash(request, "월 예산은 0 이상의 숫자로 입력해 주세요.")
        return go("/dashboard")
    user_crud.set_budget(s, user, data.monthly_budget)
    return go("/dashboard")

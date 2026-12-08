"""해지 알림 메일: 시연·확인용 수동 실행 (로그인한 본인에게만)."""
import logging

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from ..cruds import subscription as sub_crud
from ..db import get_db
from ..deps import current_user, flash, go
from ..mail import EmailSender, explain_error, get_mail_sender
from ..emails import LOGO_CID, test_email
from ..models import Subscription, User
from ..reminders import build_message, send_due_reminders

router = APIRouter(prefix="/reminders", tags=["reminders"])
log = logging.getLogger("mail")

CONSOLE_NOTE = "현재 콘솔 모드: 실제 메일은 발송되지 않아요. .env에 MAIL_BACKEND=smtp 설정이 필요해요."


def console_note(sender: EmailSender) -> str:
    problem = getattr(sender, "problem", None)
    return CONSOLE_NOTE + (f" (원인: {problem})" if problem else "")


@router.post("/test")
def send_test(request: Request, user: User | None = Depends(current_user),
              sender: EmailSender = Depends(get_mail_sender)):
    """내 이메일로 테스트 메일 한 통 보내기 → 메일 설정이 맞는지 확인."""
    if not user:
        return go("/login")
    try:
        sender.send(user.email, *test_email(user))
    except Exception as e:
        log.exception("테스트 메일 실패 (%s)", sender.describe())
        flash(request, explain_error(e, sender))
        return go("/dashboard")
    if sender.backend == "console":
        flash(request, console_note(sender) + " 메일 내용은 서버 로그에만 출력했어요.")
    else:
        flash(request, f"{user.email}로 메일을 보냈어요. 받은편지함(안 보이면 스팸함)을 확인해 주세요.")
    return go("/dashboard")


@router.post("/run")
def run_now(request: Request, user: User | None = Depends(current_user),
            s: Session = Depends(get_db), sender: EmailSender = Depends(get_mail_sender)):
    """매일 자동으로 도는 검사를 지금 바로 실행 (내 구독만)."""
    if not user:
        return go("/login")
    errors: list[Exception] = []
    n = send_due_reminders(s, sender, user_id=user.id, errors=errors)
    if errors:
        msg = f"해지 알림 {n}건 발송, {len(errors)}건 실패: {explain_error(errors[0], sender)}"
    elif n:
        msg = f"해지 알림 메일 {n}건을 보냈어요."
    else:
        msg = "오늘 보낼 해지 알림이 없어요."
    if sender.backend == "console" and not errors:
        msg += " " + console_note(sender)
    flash(request, msg)
    return go("/dashboard")


@router.get("/preview", response_class=HTMLResponse)
def preview(kind: Literal["reminder", "test"] = "reminder", user: User | None = Depends(current_user),
            s: Session = Depends(get_db)):
    """메일을 보내지 않고 브라우저에서 HTML 디자인 확인 (발표·디자인 수정용)."""
    if not user:
        return go("/login")
    if kind == "test":
        _, _, html = test_email(user)
    else:
        mine = sub_crud.list_by_status(s, user, "active")
        sub = next((x for x in mine if x.cancel_on), None) or (mine[0] if mine else None)
        if sub is None:
            sub = Subscription(name="넷플릭스", amount=13500, cycle="month", shared_count=1,
                               started_at=date.today().replace(day=1), cancel_on=date.today(),
                               cancel_url="https://www.netflix.com/cancelplan")
        elif not sub.cancel_on:
            sub = Subscription(name=sub.name, amount=sub.amount, cycle=sub.cycle, shared_count=sub.shared_count,
                               started_at=sub.started_at, cancel_on=date.today(), cancel_url=sub.cancel_url)
        _, _, html = build_message(sub, user, date.today())
    return HTMLResponse(html.replace(f"cid:{LOGO_CID}", "/static/logo.png"))

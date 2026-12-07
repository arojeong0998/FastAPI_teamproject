"""해지 알림: 해지 예정일이 된(지난) 구독에 대해 메일을 한 번만 보낸다."""
import asyncio
import logging
import os
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .emails import reminder_email
from .mail import EmailSender
from .models import Subscription, User

log = logging.getLogger("reminders")


def due_subscriptions(s: Session, today: date, user_id: int | None = None) -> list[Subscription]:
    """해지 예정일 <= 오늘, 아직 알림 안 보냄, 해지 처리 안 한(active) 구독."""
    q = select(Subscription).where(
        Subscription.status == "active",
        Subscription.cancel_on.is_not(None),
        Subscription.cancel_on <= today,
        Subscription.cancel_notified_at.is_(None),
    )
    if user_id is not None:
        q = q.where(Subscription.user_id == user_id)
    return list(s.scalars(q.order_by(Subscription.cancel_on)).all())


def build_message(sub: Subscription, user: User, today: date | None = None) -> tuple[str, str, str]:
    """(제목, 텍스트, HTML). 디자인은 app/emails.py + templates/email/ 에서."""
    return reminder_email(sub, user, today)


def send_due_reminders(s: Session, sender: EmailSender, today: date | None = None,
                       user_id: int | None = None, errors: list | None = None) -> int:
    """보낼 알림을 모두 보내고 보낸 개수를 돌려준다. 실패한 건은 표시하지 않아 다음에 다시 시도."""
    today = today or date.today()
    sent = 0
    for sub in due_subscriptions(s, today, user_id):
        user = s.get(User, sub.user_id)
        if not user:
            continue
        subject, text, html = build_message(sub, user, today)
        try:
            sender.send(user.email, subject, text, html)
        except Exception as e:  # 메일 서버 장애 등: 로그만 남기고 다음 구독으로
            log.exception("해지 알림 메일 실패 sub_id=%s (%s)", sub.id, sender.describe())
            if errors is not None:
                errors.append(e)
            continue
        sub.cancel_notified_at = datetime.now()
        s.commit()
        sent += 1
    return sent


def interval_seconds() -> int:
    return int(os.getenv("REMINDER_INTERVAL_MINUTES", "1440")) * 60   # 기본: 하루


async def reminder_loop(session_factory, get_sender) -> None:
    """서버가 켜지면 바로 한 번, 이후 REMINDER_INTERVAL_MINUTES 마다 검사."""
    while True:
        try:
            def job():
                with session_factory() as s:
                    return send_due_reminders(s, get_sender())
            n = await asyncio.to_thread(job)     # DB·SMTP는 블로킹이라 스레드에서 실행
            if n:
                log.warning("해지 알림 메일 %d건 발송", n)
        except Exception:
            log.exception("해지 알림 검사 중 오류")
        await asyncio.sleep(interval_seconds())

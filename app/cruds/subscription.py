from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import PriceHistory, Subscription, User
from ..schemas.subscription import SubscriptionIn


def list_by_status(s: Session, user: User, status: str) -> list[Subscription]:
    subs = s.scalars(select(Subscription).where(
        Subscription.user_id == user.id, Subscription.status == status)).all()
    return sorted(subs, key=lambda x: x.next_billing_date or date.max)


def get_owned(s: Session, user: User | None, sid: int) -> Subscription | None:
    """본인 구독일 때만 돌려준다. 남의 구독 id로 접근하면 None."""
    sub = s.get(Subscription, sid)
    return sub if sub and user and sub.user_id == user.id else None


def create_subscription(s: Session, user: User, data: SubscriptionIn) -> Subscription:
    sub = Subscription(user_id=user.id, **data.model_dump())
    sub.history.append(PriceHistory(amount=data.amount))
    s.add(sub)
    s.commit()
    return sub


def update_subscription(s: Session, sub: Subscription, data: SubscriptionIn) -> Subscription:
    if data.amount != sub.amount:
        sub.history.append(PriceHistory(amount=data.amount))  # 가격 변동 이력
    if data.cancel_on != sub.cancel_on:
        sub.cancel_notified_at = None   # 해지 예정일을 바꾸면 새 날짜에 다시 알림
    for k, v in data.model_dump().items():
        setattr(sub, k, v)
    s.commit()
    return sub


def apply_action(s: Session, sub: Subscription, action: str) -> None:
    if action == "cancel":
        sub.status = "canceled"
    elif action == "restore":
        sub.status = "active"
    elif action == "delete":
        s.delete(sub)
    s.commit()


def summarize(user: User, subs: list[Subscription]) -> dict:
    """대시보드 숫자 계산: 월 부담액, 카테고리별 합계, 가격 인상·예산 초과 여부."""
    total = sum(x.monthly_share for x in subs)
    cats: dict[str, int] = {}
    for x in subs:
        cats[x.category] = cats.get(x.category, 0) + x.monthly_share
    return dict(
        total=total,
        cats=cats,
        raised=[x for x in subs if x.price_change > 0],
        over=user.monthly_budget is not None and total > user.monthly_budget,
    )

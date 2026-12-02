from datetime import date, datetime
from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    monthly_budget: Mapped[int | None]
    unused_alert_days: Mapped[int] = mapped_column(default=30)


class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str]
    amount: Mapped[int]
    cycle: Mapped[str] = mapped_column(default="month")
    category: Mapped[str] = mapped_column(default="기타")
    status: Mapped[str] = mapped_column(default="active")
    shared_count: Mapped[int] = mapped_column(default=1)
    next_billing_date: Mapped[date | None]
    cancel_url: Mapped[str | None]
    last_used_at: Mapped[date] = mapped_column(default=date.today)
    history: Mapped[list["PriceHistory"]] = relationship(
        order_by="PriceHistory.id", cascade="all, delete-orphan")

    @property
    def monthly_share(self):
        return round(self.amount / self.shared_count / (12 if self.cycle == "year" else 1))

    @property
    def price_change(self):
        return self.history[-1].amount - self.history[0].amount if len(self.history) > 1 else 0


class PriceHistory(Base):
    __tablename__ = "price_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    subscription_id: Mapped[int] = mapped_column(ForeignKey("subscriptions.id"))
    amount: Mapped[int]
    changed_at: Mapped[datetime] = mapped_column(default=datetime.now)

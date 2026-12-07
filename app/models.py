from datetime import date, datetime

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .billing import next_billing
from .db import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str]
    monthly_budget: Mapped[int | None]
    unused_alert_days: Mapped[int] = mapped_column(default=30)   # 미사용 알림 기능 삭제로 현재 사용 안 함 (기존 DB 호환용)
    subscriptions: Mapped[list["Subscription"]] = relationship(
        back_populates="user", cascade="all, delete-orphan")


class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(50))
    amount: Mapped[int]
    cycle: Mapped[str] = mapped_column(String(10), default="month")      # month | year
    category: Mapped[str] = mapped_column(String(20), default="기타")
    status: Mapped[str] = mapped_column(String(10), default="active")    # active | canceled
    shared_count: Mapped[int] = mapped_column(default=1)
    started_at: Mapped[date | None]      # 가입일(첫 결제일). 다음 결제일은 여기서 계산
    cancel_on: Mapped[date | None]       # 해지 예정일 (이날 해지 알림 메일)
    cancel_notified_at: Mapped[datetime | None]  # 알림 메일 보낸 시각 (중복 발송 방지)
    cancel_url: Mapped[str | None] = mapped_column(String(500))
    last_used_at: Mapped[date] = mapped_column(default=date.today)  # 현재 사용 안 함 (기존 DB의 NOT NULL 컬럼 호환용)
    user: Mapped[User] = relationship(back_populates="subscriptions")
    history: Mapped[list["PriceHistory"]] = relationship(
        order_by="PriceHistory.id", cascade="all, delete-orphan")
    # 구독 일지: 구독을 지우면 일지도 함께 지운다
    journal: Mapped[list["JournalEntry"]] = relationship(
        back_populates="subscription", cascade="all, delete-orphan",
        order_by=lambda: (JournalEntry.entry_date.desc(), JournalEntry.id.desc()))

    @property
    def monthly_share(self) -> int:
        """내가 실제로 내는 월 금액 = 금액 ÷ 인원 ÷ (연결제면 12)"""
        return round(self.amount / self.shared_count / (12 if self.cycle == "year" else 1))

    @property
    def next_billing_date(self) -> date | None:
        """가입일 + 결제 주기로 계산한 다음 결제일 (DB에 저장하지 않음)"""
        return next_billing(self.started_at, self.cycle) if self.started_at else None

    @property
    def price_change(self) -> int:
        """처음 등록한 금액 대비 현재 금액 차이"""
        return self.history[-1].amount - self.history[0].amount if len(self.history) > 1 else 0


class PriceHistory(Base):
    __tablename__ = "price_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    subscription_id: Mapped[int] = mapped_column(ForeignKey("subscriptions.id"))
    amount: Mapped[int]
    changed_at: Mapped[datetime] = mapped_column(default=datetime.now)


class JournalEntry(Base):
    """구독 일지 한 줄. 공통 칸(제목·날짜)은 컬럼으로, 타입마다 다른 칸은 data(JSON)에 둔다.
    kind: ott(본 작품) | ai(프롬프트) | language(표현) | basic(제목·메모)
    data 예) ott: {"rating": 5, "review": "..."} / ai: {"prompt": "...", "tags": [...], "result": "..."}"""
    __tablename__ = "journal_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    subscription_id: Mapped[int] = mapped_column(
        ForeignKey("subscriptions.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(200))     # 목록에 보이는 대표 문구 (작품명·프롬프트 앞부분·표현·제목)
    entry_date: Mapped[date] = mapped_column(default=date.today)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.now, onupdate=datetime.now)
    subscription: Mapped[Subscription] = relationship(back_populates="journal")

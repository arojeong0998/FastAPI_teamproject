"""구독 일지 DB 읽기·쓰기. 일지는 사용자에 붙어 있어서, 늘 user_id 로 본인 것만 다룬다."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import JournalEntry, User
from ..schemas.journal import JournalBase


def list_entries(s: Session, user: User, category: str | None = None) -> list[JournalEntry]:
    """내 일지 (최근 날짜 먼저). category 를 주면 그 타입만."""
    q = select(JournalEntry).where(JournalEntry.user_id == user.id)
    if category:
        q = q.where(JournalEntry.category == category)
    return list(s.scalars(q.order_by(JournalEntry.entry_date.desc(), JournalEntry.id.desc())))


def count_by_category(s: Session, user: User) -> dict[str, int]:
    counts: dict[str, int] = {}
    for c in s.scalars(select(JournalEntry.category).where(JournalEntry.user_id == user.id)):
        counts[c] = counts.get(c, 0) + 1
    return counts


def get_entry(s: Session, user: User | None, eid: int) -> JournalEntry | None:
    """본인 일지일 때만 돌려준다. 남의 일지 번호면 None."""
    e = s.get(JournalEntry, eid)
    return e if e and user and e.user_id == user.id else None


def create_entry(s: Session, user: User, category: str, kind: str, data: JournalBase) -> JournalEntry:
    title, day, extra = data.to_record()
    e = JournalEntry(user_id=user.id, category=category, kind=kind, service=data.service,
                     title=title, entry_date=day or date.today(), data=extra)
    s.add(e)
    s.commit()
    return e


def update_entry(s: Session, e: JournalEntry, data: JournalBase) -> JournalEntry:
    title, day, extra = data.to_record()
    e.title, e.data, e.service = title, extra, data.service
    if day:                       # 본 날짜처럼 날짜 칸이 있는 타입만 바꾼다 (나머지는 처음 쓴 날 유지)
        e.entry_date = day
    s.commit()
    return e


def delete_entry(s: Session, e: JournalEntry) -> None:
    s.delete(e)
    s.commit()


def summary(kind: str, entries: list[JournalEntry]) -> dict:
    """목록 위에 보여 줄 짧은 요약: 개수, (영상) 평균 별점."""
    out = {"count": len(entries)}
    if kind == "ott":
        ratings = [e.data.get("rating", 0) for e in entries if e.kind == "ott"]
        if ratings:
            out["avg_rating"] = round(sum(ratings) / len(ratings), 1)
    return out

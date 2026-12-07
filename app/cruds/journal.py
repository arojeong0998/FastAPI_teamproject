"""구독 일지 DB 읽기·쓰기. 소유권 확인은 구독(get_owned)을 거쳐서만 일지에 닿게 한다."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import JournalEntry, Subscription
from ..schemas.journal import JournalBase


def list_entries(s: Session, sub: Subscription) -> list[JournalEntry]:
    return list(s.scalars(select(JournalEntry).where(JournalEntry.subscription_id == sub.id)
                          .order_by(JournalEntry.entry_date.desc(), JournalEntry.id.desc())))


def get_entry(s: Session, sub: Subscription, eid: int) -> JournalEntry | None:
    """이 구독의 일지일 때만 돌려준다. 다른 구독(남의 구독 포함)의 일지 id면 None."""
    e = s.get(JournalEntry, eid)
    return e if e and e.subscription_id == sub.id else None


def create_entry(s: Session, sub: Subscription, kind: str, data: JournalBase) -> JournalEntry:
    title, day, extra = data.to_record()
    e = JournalEntry(subscription_id=sub.id, kind=kind, title=title,
                     entry_date=day or date.today(), data=extra)
    s.add(e)
    s.commit()
    return e


def update_entry(s: Session, e: JournalEntry, data: JournalBase) -> JournalEntry:
    title, day, extra = data.to_record()
    e.title, e.data = title, extra
    if day:                       # 본 날짜처럼 날짜 칸이 있는 타입만 바꾼다 (나머지는 처음 쓴 날 유지)
        e.entry_date = day
    s.commit()
    return e


def delete_entry(s: Session, e: JournalEntry) -> None:
    s.delete(e)
    s.commit()


def summary(kind: str, entries: list[JournalEntry]) -> dict:
    """목록 위에 보여 줄 짧은 요약: 개수, (OTT) 평균 별점, (AI) 많이 쓴 태그."""
    out = {"count": len(entries)}
    if kind == "ott" and entries:
        ratings = [e.data.get("rating", 0) for e in entries if e.kind == "ott"]
        if ratings:
            out["avg_rating"] = round(sum(ratings) / len(ratings), 1)
    if kind == "ai":
        counts: dict[str, int] = {}
        for e in entries:
            for t in e.data.get("tags", []):
                counts[t] = counts.get(t, 0) + 1
        out["top_tags"] = sorted(counts, key=lambda t: -counts[t])[:5]
    return out

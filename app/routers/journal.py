"""구독 일지: 구독 카드의 '📒 일지' → 그 구독의 기록 목록·작성·수정·삭제.

구독 타입(journal_kind)에 따라 입력 칸과 검증 스키마가 달라진다 (schemas/journal.py).
본인 구독이 아니면 get_owned 가 None → 대시보드로 돌려보낸다 (남의 일지는 보이지도, 고쳐지지도 않음).
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..cruds import journal as journal_crud
from ..cruds import subscription as sub_crud
from ..db import get_db
from ..deps import current_user, error_message, go, page
from ..journal.kinds import KIND_LABEL, journal_kind
from ..models import JournalEntry, Subscription, User
from ..schemas.journal import JournalEntryOut, parse_entry

router = APIRouter(tags=["journal"])


async def form_data(request: Request) -> dict:
    """타입마다 폼 칸이 달라서 Form(...) 대신 폼 전체를 dict 로 받는다. 검증은 스키마가 한다."""
    return {k: v for k, v in (await request.form()).items() if isinstance(v, str)}


def journal_page(request: Request, user: User, s: Session, sub: Subscription,
                 entry: JournalEntry | None = None, form: dict | None = None,
                 error: str | None = None, status_code: int = 200):
    kind = journal_kind(sub)
    entries = journal_crud.list_entries(s, sub)
    return page(request, "journal.html", user, status_code=status_code, sub=sub, kind=kind,
                kind_label=KIND_LABEL[kind], entries=entries, entry=entry, form=form or {},
                error=error, summary=journal_crud.summary(kind, entries))


def entry_form_values(e: JournalEntry) -> dict:
    """수정 화면에서 칸을 채울 값 (DB → 폼 이름)."""
    d = e.data or {}
    if e.kind == "ott":
        return {"title": e.title, "rating": d.get("rating"), "review": d.get("review", ""),
                "watched_on": e.entry_date.isoformat()}
    if e.kind == "ai":
        return {"prompt": d.get("prompt", ""), "tags": ", ".join(d.get("tags", [])), "result": d.get("result", "")}
    if e.kind == "language":
        return {"expression": e.title, "meaning": d.get("meaning", ""), "example": d.get("example", "")}
    return {"title": e.title, "memo": d.get("memo", "")}


@router.get("/subscriptions/{sid}/journal")
def journal_list(sid: int, request: Request, user: User | None = Depends(current_user),
                 s: Session = Depends(get_db)):
    sub = sub_crud.get_owned(s, user, sid)
    return journal_page(request, user, s, sub) if sub else go("/dashboard")


@router.post("/subscriptions/{sid}/journal")
def journal_create(sid: int, request: Request, raw: dict = Depends(form_data),
                   user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    sub = sub_crud.get_owned(s, user, sid)
    if not sub:
        return go("/dashboard")
    kind = journal_kind(sub)
    try:
        data = parse_entry(kind, raw)
    except ValidationError as e:
        return journal_page(request, user, s, sub, form=raw, error=error_message(e), status_code=400)
    journal_crud.create_entry(s, sub, kind, data)
    return go(f"/subscriptions/{sid}/journal")


@router.get("/subscriptions/{sid}/journal/{eid}/edit")
def journal_edit_form(sid: int, eid: int, request: Request,
                      user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    sub = sub_crud.get_owned(s, user, sid)
    e = journal_crud.get_entry(s, sub, eid) if sub else None
    if not e:
        return go("/dashboard")
    return journal_page(request, user, s, sub, entry=e, form=entry_form_values(e))


@router.post("/subscriptions/{sid}/journal/{eid}")
def journal_update(sid: int, eid: int, request: Request, raw: dict = Depends(form_data),
                   user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    sub = sub_crud.get_owned(s, user, sid)
    e = journal_crud.get_entry(s, sub, eid) if sub else None
    if not e:
        return go("/dashboard")
    try:
        data = parse_entry(e.kind, raw)     # 처음 쓸 때의 타입 형식으로 검증
    except ValidationError as err:
        return journal_page(request, user, s, sub, entry=e, form=raw, error=error_message(err),
                            status_code=400)
    journal_crud.update_entry(s, e, data)
    return go(f"/subscriptions/{sid}/journal")


@router.post("/subscriptions/{sid}/journal/{eid}/delete")
def journal_delete(sid: int, eid: int, user: User | None = Depends(current_user),
                   s: Session = Depends(get_db)):
    sub = sub_crud.get_owned(s, user, sid)
    e = journal_crud.get_entry(s, sub, eid) if sub else None
    if e:
        journal_crud.delete_entry(s, e)
    return go(f"/subscriptions/{sid}/journal" if sub else "/dashboard")


@router.get("/api/subscriptions/{sid}/journal", response_model=list[JournalEntryOut], tags=["api"])
def journal_api(sid: int, user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    """(JSON) 내 구독 하나의 일지 목록. 로그인 안 했으면 401, 남의 구독이면 404."""
    if not user:
        raise HTTPException(401, "로그인이 필요해요.")
    sub = sub_crud.get_owned(s, user, sid)
    if not sub:
        raise HTTPException(404, "구독을 찾을 수 없어요.")
    return journal_crud.list_entries(s, sub)

"""구독 일지: 구독과 따로 보관하는 기록장.

- GET  /journal?tab=영상            타입별 탭으로 내 일지 모아 보기
- GET  /journal?tab=영상&write=영상 '새 기록 쓰기' → 고른 타입의 양식 열기
- POST /journal                     새 기록 (category 로 양식·검증 스키마가 정해진다)
- GET/POST /journal/{id}/edit, /journal/{id}, /journal/{id}/delete   수정·삭제
- GET  /api/journal                 (JSON) 내 일지
일지는 사용자에 붙어 있어서 구독을 지워도 남는다. 남의 일지 번호로 오면 목록으로 돌려보낸다.
"""
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..cruds import journal as journal_crud
from ..cruds import subscription as sub_crud
from ..db import get_db
from ..deps import current_user, error_message, go, page
from ..finder.search import load_data
from ..journal.kinds import (ALL_TAB, FINDER_CATEGORY, KIND_LABEL, TYPES, kind_of, tab_order,
                             type_for_subscription)
from ..models import JournalEntry, User
from ..presets import LOGOS
from ..schemas.journal import JournalEntryOut, parse_entry

router = APIRouter(tags=["journal"])


async def form_data(request: Request) -> dict:
    """타입마다 폼 칸이 달라서 Form(...) 대신 폼 전체를 dict 로 받는다. 검증은 타입별 스키마가 한다."""
    return {k: v for k, v in (await request.form()).items() if isinstance(v, str)}


def service_options(s: Session, user: User, category: str) -> list[str]:
    """서비스 이름 추천: 내 구독 중 이 타입인 것 → 예전에 쓴 이름 → 구독 찾기 데이터 순서."""
    names = [x.name for x in sub_crud.list_by_status(s, user, "active")
             if type_for_subscription(x.name, x.category) == category]
    names += [e.service for e in journal_crud.list_entries(s, user, category)]
    names += [x["name"] for x in load_data()["services"] if x["category"] == FINDER_CATEGORY.get(category)]
    return list(dict.fromkeys(n for n in names if n))      # 순서 유지하며 중복 제거


def journal_page(request: Request, user: User, s: Session, tab: str = ALL_TAB,
                 write: str | None = None, entry: JournalEntry | None = None,
                 form: dict | None = None, error: str | None = None, status_code: int = 200):
    counts = journal_crud.count_by_category(s, user)
    tabs = [(ALL_TAB, sum(counts.values()))] + [(t, counts.get(t, 0)) for t in tab_order(set(counts))]
    if tab not in dict(tabs):
        tab = ALL_TAB
    entries = journal_crud.list_entries(s, user, None if tab == ALL_TAB else tab)
    if entry:                                   # 수정 중이면 그 기록의 타입 양식
        write = entry.category
    if write is not None and write not in TYPES and not entry:
        write = None
    kind = kind_of(write) if write else None
    if entry:
        kind = entry.kind
    return page(request, "journal_all.html", user, status_code=status_code,
                tabs=tabs, tab=tab, entries=entries, types=list(TYPES),
                # 팝업의 기본 타입: 지금 보고 있는 탭 (전체 탭이면 영상)
                default_type=tab if tab in TYPES else "영상",
                kinds={t: kind_of(t) for t in TYPES}, kind_labels=KIND_LABEL,
                write=write, kind=kind, entry=entry, form=form or {}, error=error,
                options={t: service_options(s, user, t) for t in TYPES},
                summary=journal_crud.summary(kind_of(tab) if tab != ALL_TAB else "", entries),
                colors={e.service: LOGOS.get(e.service, ("", "#111111"))[1] for e in entries})


def entry_form_values(e: JournalEntry) -> dict:
    """수정 화면에서 칸을 채울 값 (DB → 폼 이름)."""
    d = e.data or {}
    base = {"service": e.service}
    if e.kind == "ott":
        return base | {"title": e.title, "rating": d.get("rating"), "review": d.get("review", ""),
                       "watched_on": e.entry_date.isoformat()}
    if e.kind == "ai":
        return base | {"title": e.title, "prompt": d.get("prompt", ""),
                       "result": d.get("result", "")}
    if e.kind == "language":
        return base | {"expression": e.title, "meaning": d.get("meaning", ""), "example": d.get("example", "")}
    return base | {"title": e.title, "memo": d.get("memo", "")}


@router.get("/journal")
def journal_list(request: Request, tab: str = Query(ALL_TAB, max_length=20),
                 write: str | None = Query(None, max_length=20),
                 user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    if not user:
        return go("/login")
    if write in TYPES:          # 타입을 고르면 그 타입 탭도 함께 열어, 쓰는 양식과 아래 목록이 맞게
        tab = write
    return journal_page(request, user, s, tab=tab, write=write)


@router.post("/journal")
def journal_create(request: Request, raw: dict = Depends(form_data),
                   user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    if not user:
        return go("/login")
    category = raw.get("category", "")
    if category not in TYPES:
        return journal_page(request, user, s, form=raw, error="구독 타입을 골라 주세요.", status_code=400)
    try:
        data = parse_entry(kind_of(category), raw)
    except ValidationError as e:
        return journal_page(request, user, s, tab=category, write=category, form=raw,
                            error=error_message(e), status_code=400)
    journal_crud.create_entry(s, user, category, kind_of(category), data)
    return go(f"/journal?tab={category}")


@router.get("/journal/{eid}/edit")
def journal_edit_form(eid: int, request: Request,
                      user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    e = journal_crud.get_entry(s, user, eid)
    if not e:
        return go("/journal" if user else "/login")
    return journal_page(request, user, s, tab=e.category, entry=e, form=entry_form_values(e))


@router.post("/journal/{eid}")
def journal_update(eid: int, request: Request, raw: dict = Depends(form_data),
                   user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    e = journal_crud.get_entry(s, user, eid)
    if not e:
        return go("/journal" if user else "/login")
    try:
        data = parse_entry(e.kind, raw)     # 처음 쓸 때의 타입 양식으로 검증
    except ValidationError as err:
        return journal_page(request, user, s, tab=e.category, entry=e, form=raw,
                            error=error_message(err), status_code=400)
    journal_crud.update_entry(s, e, data)
    return go(f"/journal?tab={e.category}")


@router.post("/journal/{eid}/delete")
def journal_delete(eid: int, next: str = Form(""), user: User | None = Depends(current_user),
                   s: Session = Depends(get_db)):
    e = journal_crud.get_entry(s, user, eid)
    if e:
        journal_crud.delete_entry(s, e)
    # 보고 있던 탭으로 돌아간다 (우리 사이트의 /journal 주소만 허용)
    return go(next if next.startswith("/journal") else "/journal")


@router.get("/api/journal", response_model=list[JournalEntryOut], tags=["api"])
def journal_api(category: str | None = Query(None, max_length=20),
                user: User | None = Depends(current_user), s: Session = Depends(get_db)):
    """(JSON) 내 일지 목록. category 로 타입만 고를 수 있다. 로그인 안 했으면 401."""
    if not user:
        raise HTTPException(401, "로그인이 필요해요.")
    return journal_crud.list_entries(s, user, category)

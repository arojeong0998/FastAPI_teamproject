"""JSON API. 대시보드의 '이번 주 추천' 팝업이 fetch 로 부른다. (Swagger: /docs)

비동기 처리:
- 핸들러는 async def. 추천 Provider 는 await 로 호출한다 (TMDB 는 httpx.AsyncClient).
- DB 는 동기 SQLAlchemy 세션이라 그대로 부르면 이벤트 루프가 멈춘다.
  그래서 DB 조회는 run_in_threadpool 로 스레드에 넘기고 await 한다.
- 여러 구독의 추천은 asyncio.gather 로 동시에 만든다 (외부 API 를 여러 번 불러도 기다림이 겹친다).
"""
import asyncio
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from ..cruds import subscription as sub_crud
from ..db import get_db
from ..deps import current_user
from ..models import Subscription, User
from ..recommend.providers import (DISPLAY, Recommender, RecommendationUnavailable,
                                   get_recommender, kind_of, week_key)
from ..schemas.recommendation import RecGroup, RecItem

router = APIRouter(prefix="/api", tags=["api"])


def require_user(user: User | None = Depends(current_user)) -> User:
    if not user:
        raise HTTPException(401, "로그인이 필요해요.")
    return user


def today() -> date:
    """오늘 날짜 의존성 (테스트에서 주차를 고정할 수 있게)."""
    return date.today()


async def make_group(sub: Subscription, rec: Recommender, day: date) -> RecGroup:
    year, week = week_key(day)
    base = dict(subscription_id=sub.id, name=sub.name, category=sub.category,
                week=f"{year}년 {week}주차")
    try:
        kind, provider, data = await rec.for_subscription(sub, day)
    except RecommendationUnavailable as e:
        kind = kind_of(sub)
        return RecGroup(**base, kind=kind, display=DISPLAY[kind], title="추천을 불러오지 못했어요",
                        source="error", error=str(e))
    items = [RecItem(rank=i + 1 if DISPLAY[kind] == "rank" else None, **it)
             for i, it in enumerate(data["items"])]
    return RecGroup(**base, kind=kind, display=DISPLAY[kind], title=data["title"],
                    source=provider.source, items=items)


@router.get("/recommendations", response_model=list[RecGroup],
            summary="내 구독(해지 제외)별 이번 주 추천")
async def recommendations(user: User = Depends(require_user), s: Session = Depends(get_db),
                          rec: Recommender = Depends(get_recommender), day: date = Depends(today)):
    subs = await run_in_threadpool(sub_crud.list_by_status, s, user, "active")   # 동기 DB → 스레드
    return await asyncio.gather(*(make_group(sub, rec, day) for sub in subs))     # 구독별 추천 동시 처리


@router.get("/subscriptions/{sid}/recommendations", response_model=RecGroup,
            summary="구독 하나의 이번 주 추천")
async def subscription_recommendations(sid: int, user: User = Depends(require_user),
                                       s: Session = Depends(get_db),
                                       rec: Recommender = Depends(get_recommender),
                                       day: date = Depends(today)):
    sub = await run_in_threadpool(sub_crud.get_owned, s, user, sid)   # 소유권 확인(동기 DB) → 스레드
    if not sub or sub.status != "active":
        raise HTTPException(404, "구독을 찾을 수 없어요.")
    return await make_group(sub, rec, day)

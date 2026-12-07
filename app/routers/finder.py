"""구독 찾기: 목적이나 작품 이름으로 맞는 구독 서비스를 찾는다.

- GET /finder?q=...      화면 (로그인 없이도 볼 수 있음. '내 구독에 추가'를 누르면 로그인 필요)
- GET /api/finder?q=...  같은 결과를 JSON 으로 (response_model → Swagger 에 스키마 표시)
검색은 FinderProvider.search() 를 await 한다. 지금은 JSON 데이터라 바로 끝나지만,
외부 API Provider 로 바꿔도 핸들러는 그대로 둘 수 있다.
"""
from fastapi import APIRouter, Depends, Query, Request

from ..deps import current_user, page
from ..finder.search import FinderProvider, get_finder
from ..models import User
from ..schemas.finder import FinderResult

router = APIRouter(tags=["finder"])

QUERY = Query("", max_length=50, description="목적(예: 영어 공부)이나 작품 이름(예: 오징어 게임)")


@router.get("/api/finder", response_model=FinderResult)
async def finder_api(q: str = QUERY, finder: FinderProvider = Depends(get_finder)):
    return await finder.search(q)


@router.get("/finder")
async def finder_page(request: Request, q: str = Query("", max_length=50),
                      finder: FinderProvider = Depends(get_finder),
                      user: User | None = Depends(current_user)):
    result = await finder.search(q)
    return page(request, "finder.html", user, result=result, q=q.strip())

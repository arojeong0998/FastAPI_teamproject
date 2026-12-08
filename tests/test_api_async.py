"""비동기 API 테스트: httpx.AsyncClient + ASGITransport + pytest-asyncio.

서버를 띄우지 않고 FastAPI 앱(ASGI)에 바로 요청을 보낸다. 테스트 함수도 async def 이고
응답은 await 로 받는다. (HTML 화면 테스트는 기존 동기 TestClient 를 그대로 쓴다)
"""
import asyncio
from datetime import date

import httpx
import pytest

from app.main import app
from app.models import Subscription
from app.recommend.providers import (RecommendationUnavailable, TmdbVideoProvider,
                                     build_recommender, get_recommender)
from app.routers.api import today

FIXED_DAY = date(2026, 12, 7)
NETFLIX = Subscription(name="넷플릭스", category="영상")


@pytest.fixture
async def aclient(db_session):
    """비동기 테스트 클라이언트. db_session 픽스처가 get_db 를 인메모리 DB로 바꿔 둔다."""
    app.dependency_overrides[today] = lambda: FIXED_DAY
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.pop(today, None)


async def signup(client, email="a@test.com"):
    r = await client.post("/signup", data={"email": email, "password": "secret12"})
    assert r.status_code == 303


async def add(client, preset):
    r = await client.post("/subscriptions", data={"preset": preset, "amount": "10000"})
    assert r.status_code == 303


# ---------- 추천 API (async def 핸들러) ----------

async def test_api_requires_login(aclient):
    r = await aclient.get("/api/recommendations")
    assert r.status_code == 401


async def test_recommendations_for_my_subscriptions(aclient):
    await signup(aclient)
    await add(aclient, "넷플릭스")
    await add(aclient, "배민클럽")
    r = await aclient.get("/api/recommendations")
    assert r.status_code == 200
    groups = {g["name"]: g for g in r.json()}
    assert groups["넷플릭스"]["items"][0]["title"] == "굿파트너2"
    assert groups["넷플릭스"]["week"] == "2026년 50주차"
    assert groups["배민클럽"]["display"] == "grid"


async def test_providers_run_concurrently(aclient):
    """구독 2개의 추천을 asyncio.gather 로 동시에 만든다: 0.3초씩 걸리는 Provider 2개 → 합계 0.6초가 아니라 약 0.3초."""
    import time

    class Slow:
        source = "slow"
        async def recommend(self, sub, day):
            await asyncio.sleep(0.3)                # 외부 API 를 기다리는 시간
            return {"title": "느린 추천", "items": [{"title": sub.name}]}

    rec = build_recommender(video_backend="static")
    rec.providers["video"] = rec.providers["delivery"] = Slow()
    app.dependency_overrides[get_recommender] = lambda: rec
    try:
        await signup(aclient)
        await add(aclient, "넷플릭스")
        await add(aclient, "배민클럽")
        start = time.perf_counter()
        r = await aclient.get("/api/recommendations")
        elapsed = time.perf_counter() - start
        assert r.status_code == 200 and len(r.json()) == 2
        assert elapsed < 0.55, f"동시에 처리되지 않았어요 ({elapsed:.2f}초)"
    finally:
        app.dependency_overrides.pop(get_recommender, None)


async def test_other_users_subscription_is_404(aclient, db_session):
    await signup(aclient, "owner@test.com")
    await add(aclient, "넷플릭스")
    with db_session() as s:
        sid = s.query(Subscription).one().id
    assert (await aclient.get(f"/api/subscriptions/{sid}/recommendations")).status_code == 200
    await aclient.post("/logout")
    await signup(aclient, "other@test.com")
    assert (await aclient.get(f"/api/subscriptions/{sid}/recommendations")).status_code == 404


async def test_slow_provider_is_awaited_and_failure_isolated(aclient):
    """dependency_overrides 로 가짜 Provider 주입: 하나는 await 로 기다리고, 하나는 실패."""
    class Slow:
        source = "slow"
        async def recommend(self, sub, day):
            await asyncio.sleep(0.05)               # 외부 API 를 기다리는 상황 흉내
            return {"title": "느린 추천", "items": [{"title": "A"}]}

    class Broken:
        source = "broken"
        async def recommend(self, sub, day):
            raise RecommendationUnavailable("외부 API 응답 없음")

    rec = build_recommender(video_backend="static")
    rec.providers["video"], rec.providers["delivery"] = Slow(), Broken()
    app.dependency_overrides[get_recommender] = lambda: rec
    try:
        await signup(aclient)
        await add(aclient, "넷플릭스")
        await add(aclient, "배민클럽")
        groups = {g["name"]: g for g in (await aclient.get("/api/recommendations")).json()}
        assert groups["넷플릭스"]["title"] == "느린 추천" and groups["넷플릭스"]["source"] == "slow"
        assert groups["배민클럽"]["error"] == "외부 API 응답 없음" and groups["배민클럽"]["items"] == []
    finally:
        app.dependency_overrides.pop(get_recommender, None)


# ---------- TMDB Provider (httpx.AsyncClient + MockTransport, 실제 네트워크 없음) ----------

def tmdb(handler):
    return TmdbVideoProvider("test-key", timeout=1, transport=httpx.MockTransport(handler))


async def test_tmdb_success():
    def handler(request):
        assert request.url.path == "/3/trending/tv/week"
        assert request.url.params["api_key"] == "test-key"
        return httpx.Response(200, json={"results": [
            {"name": "드라마 A", "poster_path": "/a.jpg"}, {"name": "드라마 B", "poster_path": None}]})
    data = await tmdb(handler).recommend(NETFLIX, FIXED_DAY)
    assert [i["title"] for i in data["items"]] == ["드라마 A", "드라마 B"]
    assert data["items"][0]["image"] == "https://image.tmdb.org/t/p/w185/a.jpg"
    assert data["items"][1]["image"] is None


async def test_tmdb_bad_key():
    with pytest.raises(RecommendationUnavailable, match="올바르지 않아요"):
        await tmdb(lambda r: httpx.Response(401, json={})).recommend(NETFLIX, FIXED_DAY)


async def test_tmdb_server_error():
    with pytest.raises(RecommendationUnavailable, match="500"):
        await tmdb(lambda r: httpx.Response(500)).recommend(NETFLIX, FIXED_DAY)


async def test_tmdb_timeout():
    def handler(request):
        raise httpx.ReadTimeout("느림", request=request)
    with pytest.raises(RecommendationUnavailable, match="응답이 늦어요"):
        await tmdb(handler).recommend(NETFLIX, FIXED_DAY)


async def test_tmdb_without_key():
    with pytest.raises(RecommendationUnavailable, match="설정되지 않았어요"):
        await TmdbVideoProvider(None).recommend(NETFLIX, FIXED_DAY)

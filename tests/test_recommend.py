import asyncio
from datetime import date

import pytest

from app.main import app
from app.models import Subscription
from app.recommend.providers import (DISPLAY, RecommendationUnavailable,
                                     StaticProvider, TmdbVideoProvider, build_recommender,
                                     get_recommender, kind_of, load_data, rotate)
from app.routers.api import today

FIXED_DAY = date(2026, 12, 7)     # 2026년 50주차 (ISO)


def run(coro):
    """동기 테스트에서 async Provider 결과를 받기 위한 도우미."""
    return asyncio.run(coro)


@pytest.fixture
def fixed_day():
    app.dependency_overrides[today] = lambda: FIXED_DAY
    yield FIXED_DAY
    app.dependency_overrides.pop(today, None)


def add(client, **data):
    return client.post("/subscriptions", data={"amount": "10000", **data}, follow_redirects=False)


# ---------- Provider 단위 테스트 ----------

def test_data_file_has_every_kind_with_enough_items():
    data = load_data()
    for kind in DISPLAY:
        assert len(data[kind]["items"]) >= 5, kind


@pytest.mark.parametrize("name,category,kind", [
    ("넷플릭스", "영상", "video"), ("ChatGPT", "AI", "ai"), ("배민클럽", "쇼핑·배달", "delivery"),
    ("쿠팡 와우", "쇼핑·배달", "shopping"), ("멜론", "음악", "music"),
    ("구글 드라이브", "클라우드", "cloud"), ("밀리의 서재", "기타", "generic"),
])
def test_kind_of(name, category, kind):
    assert kind_of(Subscription(name=name, category=category)) == kind


def test_rotation_is_weekly_and_deterministic():
    items = list(range(10))
    mon, sun, next_mon = date(2026, 12, 7), date(2026, 12, 13), date(2026, 12, 14)
    assert rotate(items, mon) == rotate(items, sun)          # 같은 주 → 같은 결과
    assert rotate(items, mon) != rotate(items, next_mon)     # 다음 주 → 바뀜
    assert len(rotate(items, mon)) == 5 and len(set(rotate(items, mon))) == 5
    assert rotate([1, 2], mon) in ([1, 2], [2, 1])           # 5개보다 적으면 있는 만큼


def test_tmdb_backend_switch_and_stub():
    rec = build_recommender(video_backend="tmdb")
    assert isinstance(rec.providers["video"], TmdbVideoProvider)
    with pytest.raises(RecommendationUnavailable):
        run(rec.providers["video"].recommend(Subscription(name="넷플릭스", category="영상"), FIXED_DAY))
    assert isinstance(build_recommender(video_backend="static").providers["video"], StaticProvider)


# ---------- API 테스트 ----------

def test_api_requires_login(client):
    assert client.get("/api/recommendations").status_code == 401


def test_api_groups_for_active_subscriptions(login, client, fixed_day):
    login()
    add(client, preset="넷플릭스")
    add(client, preset="ChatGPT")
    add(client, preset="배민클럽")
    r = client.get("/api/recommendations")
    assert r.status_code == 200
    groups = {g["name"]: g for g in r.json()}
    assert set(groups) == {"넷플릭스", "ChatGPT", "배민클럽"}
    video = groups["넷플릭스"]
    assert video["display"] == "rank" and video["source"] == "static"
    assert [i["rank"] for i in video["items"]] == [1, 2, 3, 4, 5]
    assert video["week"] == "2026년 50주차"
    assert all(i["prompt"] for i in groups["ChatGPT"]["items"])      # 복사할 프롬프트
    assert groups["배민클럽"]["display"] == "grid"


def test_api_excludes_canceled(login, client, db_session):
    login()
    add(client, preset="넷플릭스")
    add(client, preset="ChatGPT")
    with db_session() as s:
        sid = s.query(Subscription).filter_by(name="넷플릭스").one().id
    client.post(f"/subscriptions/{sid}/cancel")
    names = [g["name"] for g in client.get("/api/recommendations").json()]
    assert names == ["ChatGPT"]
    assert client.get(f"/api/subscriptions/{sid}/recommendations").status_code == 404


def test_single_subscription_endpoint_checks_owner(login, client, db_session):
    login("owner@test.com")
    add(client, preset="넷플릭스")
    with db_session() as s:
        sid = s.query(Subscription).one().id
    assert client.get(f"/api/subscriptions/{sid}/recommendations").json()["kind"] == "video"
    client.post("/logout")
    login("other@test.com")
    assert client.get(f"/api/subscriptions/{sid}/recommendations").status_code == 404


def test_provider_failure_is_reported_per_group(login, client):
    """외부 API 하나가 실패해도 다른 구독 추천은 정상으로 나온다 (dependency_overrides 사용)."""
    class Broken:
        source = "broken"
        async def recommend(self, sub, day):
            raise RecommendationUnavailable("외부 API 응답 없음")

    rec = build_recommender(video_backend="static")
    rec.providers["video"] = Broken()
    app.dependency_overrides[get_recommender] = lambda: rec
    try:
        login()
        add(client, preset="넷플릭스")
        add(client, preset="ChatGPT")
        groups = {g["name"]: g for g in client.get("/api/recommendations").json()}
        assert groups["넷플릭스"]["error"] == "외부 API 응답 없음" and groups["넷플릭스"]["items"] == []
        assert groups["ChatGPT"]["error"] is None and len(groups["ChatGPT"]["items"]) == 5
    finally:
        app.dependency_overrides.pop(get_recommender, None)


def test_dashboard_has_card_button_and_dialog(login, client, db_session):
    login()
    client.post("/subscriptions", data={"preset": "넷플릭스", "amount": "13500"})
    with db_session() as s:
        sid = s.query(Subscription).one().id
    text = client.get("/dashboard").text
    # 각 구독 카드에 '✨ 추천' 버튼 (수정 버튼보다 앞), 헤더의 전체 추천 버튼은 없음
    assert f'class="sm rec-card-btn" data-sid="{sid}"' in text
    assert text.index("rec-card-btn") < text.index(f'/subscriptions/{sid}/edit')
    assert "이번 주 추천</button>" not in text and 'id="rec-tabs"' not in text
    assert '<dialog id="rec-dialog"' in text and "실시간 순위가 아니에요" in text
    assert text.count("recommend.js") == 1 and '<main class="wide">' in text


def test_canceled_card_has_no_recommend_button(login, client, db_session):
    login()
    client.post("/subscriptions", data={"preset": "넷플릭스", "amount": "13500"})
    with db_session() as s:
        sid = s.query(Subscription).one().id
    client.post(f"/subscriptions/{sid}/cancel")
    assert "rec-card-btn" not in client.get("/dashboard").text


def test_openapi_documents_recommendation_api(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/recommendations" in paths
    assert "/api/subscriptions/{sid}/recommendations" in paths


# ---------- 영상 TOP 5 (고정 순위) + 포스터 이미지 ----------

TOP5 = ["굿파트너2", "기프트", "100일의 거짓말", "푸른길", "문무"]


def test_video_top5_fixed_order_every_week():
    p = StaticProvider("video", load_data())
    sub = Subscription(name="넷플릭스", category="영상")
    for day in (FIXED_DAY, date(2026, 12, 14), date(2027, 3, 1)):    # 주가 바뀌어도 순서 그대로
        assert [i["title"] for i in run(p.recommend(sub, day))["items"]] == TOP5


def test_video_image_missing_gives_none(monkeypatch, tmp_path):
    from app.recommend import providers
    monkeypatch.setattr(providers, "IMAGE_DIR", tmp_path)          # 이미지 폴더가 비어 있음
    items = run(StaticProvider("video", load_data()).recommend(Subscription(name="x", category="영상"), FIXED_DAY))["items"]
    assert all(i["image"] is None for i in items)                   # → 화면에서 대체 타일


def test_video_image_url_when_file_exists(monkeypatch, tmp_path):
    from app.recommend import providers
    (tmp_path / "video-1.jpg").write_bytes(b"jpg")
    monkeypatch.setattr(providers, "IMAGE_DIR", tmp_path)
    items = run(StaticProvider("video", load_data()).recommend(Subscription(name="x", category="영상"), FIXED_DAY))["items"]
    assert items[0]["image"] == "/static/recommend/video-1.jpg" and items[1]["image"] is None


def test_image_name_cannot_escape_folder():
    from app.recommend.providers import image_url
    assert image_url("../main.py") is None and image_url("..") is None and image_url(None) is None


def test_api_video_items_have_rank_title_and_optional_image(login, client, fixed_day):
    login()
    add(client, preset="넷플릭스")
    add(client, preset="ChatGPT")
    groups = {g["name"]: g for g in client.get("/api/recommendations").json()}
    video = groups["넷플릭스"]["items"]
    assert [i["title"] for i in video] == TOP5 and [i["rank"] for i in video] == [1, 2, 3, 4, 5]
    assert all("image" in i for i in video)                          # 응답 스키마에 image 필드
    assert all("image" in i for i in groups["ChatGPT"]["items"])     # AI도 이미지 자리(없으면 None)


def test_dashboard_note_is_honest(login, client):
    login()
    assert "발표용으로 직접 정리한 추천 목록이에요" in client.get("/dashboard").text



# ---------- 배달 사진 카드 + AI 예시 이미지 ----------

def test_delivery_menu_fixed_with_photos():
    items = run(StaticProvider("delivery", load_data()).recommend(Subscription(name="배민클럽", category="쇼핑·배달"), FIXED_DAY))["items"]
    assert [i["title"] for i in items] == ["치킨", "떡볶이", "샐러드", "피자", "마라탕"]
    assert [i["image"] for i in items] == [f"/static/recommend/delivery-{n}.jpg" for n in range(1, 6)]


def test_ai_prompts_have_optional_image_slots(monkeypatch, tmp_path):
    from app.recommend import providers
    monkeypatch.setattr(providers, "IMAGE_DIR", tmp_path)          # 아직 이미지가 없을 때
    items = run(StaticProvider("ai", load_data()).recommend(Subscription(name="ChatGPT", category="AI"), FIXED_DAY))["items"]
    assert 3 <= len(items) <= 5
    assert all(i["prompt"] and "image" in i and i["image"] is None for i in items)   # → 대체 타일


def test_every_image_in_data_is_a_safe_file_name():
    data = load_data()
    for kind in DISPLAY:
        for it in data[kind]["items"]:
            if "image" in it:
                assert "/" not in it["image"] and it["image"].endswith(".jpg")

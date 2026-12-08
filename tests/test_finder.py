"""구독 찾기: 목적·작품 검색, JSON API, 화면, 구독 추가 폼 연결."""
import asyncio
from urllib.parse import parse_qs, urlparse

import pytest

from app.finder.search import StaticFinder, get_finder, josa, load_data, norm
from app.main import app
from app.presets import PRESETS
from app.schemas.finder import FinderResult


@pytest.fixture(scope="module")
def finder():
    return StaticFinder(load_data())


def search(finder, q):
    return asyncio.run(finder.search(q))


def names(result):
    return [it.name for it in result.items]


# ---------- 데이터 ----------

def test_data_is_consistent():
    data = load_data()
    ids = {s["id"] for s in data["services"]}
    assert 15 <= len(ids) == len(data["services"])          # id 중복 없음
    assert len(data["titles"]) >= 15
    for s in data["services"]:
        assert s["price"] >= 0 and 0 <= s["rating"] <= 5 and s["tags"]
        assert s["preset"] is None or s["preset"] in PRESETS   # 서비스 목록과 이름이 맞아야 폼이 미리 선택됨
    for t in data["titles"]:
        assert t["services"] and set(t["services"]) <= ids
    assert data["price_date"] and "팀" in data["rating_note"]


# ---------- 검색 ----------

def test_norm_ignores_case_spaces_and_marks():
    assert norm(" 피지컬: 100 ") == "피지컬100"
    assert norm("SNL") == "snl"


def test_josa():
    assert josa("오징어 게임") == "을" and josa("무빙") == "을" and josa("더 글로리") == "를"


def test_english_study_suggests_speak_and_duolingo(finder):
    r = search(finder, "영어 공부")
    assert set(names(r)[:2]) == {"스픽", "듀오링고"}
    assert not r.titles


def test_drama_title_finds_ott(finder):
    r = search(finder, "오징어게임")                     # 띄어쓰기 없이도
    assert names(r)[0] == "넷플릭스"
    assert r.titles[0].title == "오징어 게임" and r.titles[0].services == ["넷플릭스"]
    assert "드라마 '오징어 게임'을 볼 수 있어요" in r.items[0].reasons


def test_title_alias(finder):
    assert names(search(finder, "케데헌"))[0] == "넷플릭스"
    assert names(search(finder, "무빙"))[0] == "디즈니+"
    assert names(search(finder, "snl"))[0] == "쿠팡플레이"


def test_purpose_keywords(finder):
    assert set(names(search(finder, "사진 백업"))[:2]) == {"Google One", "iCloud+"}
    assert "밀리의 서재" in names(search(finder, "책 읽기"))
    assert names(search(finder, "배달"))[0] in {"배민클럽", "쿠팡 와우"}


def test_results_sorted_and_limited(finder):
    r = search(finder, "드라마")
    assert 1 < len(r.items) <= 6
    ratings = [it.rating for it in r.items]
    assert ratings == sorted(ratings, reverse=True)       # 같은 점수면 팀 평가 높은 순


def test_no_result_keeps_suggestions(finder):
    r = search(finder, "우주여행")
    assert r.items == [] and r.suggestions
    assert search(finder, "   ").items == []


def test_add_url_preset_or_prefilled(finder):
    netflix = search(finder, "넷플릭스").items[0]
    assert parse_qs(urlparse(netflix.add_url).query) == {"preset": ["넷플릭스"]}
    speak = next(it for it in search(finder, "영어").items if it.name == "스픽")
    q = parse_qs(urlparse(speak.add_url).query)
    assert q["name"] == ["스픽"] and q["amount"] == [str(speak.price)] and q["category"] == ["교육"]


# ---------- API · 화면 ----------

def test_finder_api(client):
    r = client.get("/api/finder", params={"q": "영어 공부"})
    assert r.status_code == 200
    body = FinderResult(**r.json())
    assert body.price_date and body.items[0].rating is not None
    assert client.get("/api/finder", params={"q": "가" * 51}).status_code == 422


def test_finder_api_uses_dependency(client):
    class Fake:
        source = "fake"

        async def search(self, q):
            return FinderResult(query=q, price_date="2026-01-01", price_note="", rating_note="")

    app.dependency_overrides[get_finder] = lambda: Fake()
    try:
        assert client.get("/api/finder?q=x").json()["price_date"] == "2026-01-01"
    finally:
        app.dependency_overrides.pop(get_finder)


def test_finder_page_without_login(client):
    html = client.get("/finder").text
    assert "어떤 구독이 필요하세요?" in html and 'name="q"' in html
    assert "검색 결과" not in html and "기준이에요" in html
    html = client.get("/finder", params={"q": "오징어 게임"}).text
    assert "검색 결과" in html and "넷플릭스" in html and "월 13,500원" in html
    assert "팀 평가" in html and 'href="/subscriptions/new?preset=' in html
    assert 'href="/finder"' in html                       # 상단 메뉴


def test_finder_page_no_result(client):
    html = client.get("/finder", params={"q": "우주여행"}).text
    assert "찾지 못했어요" in html


def test_add_from_finder_prefills_form(login, client):
    login()
    html = client.get("/subscriptions/new", params={"name": "스픽", "amount": 26875, "category": "교육"}).text
    assert 'value="스픽"' in html and 'value="26875"' in html and 'value="교육"' in html
    html = client.get("/subscriptions/new", params={"preset": "넷플릭스"}).text
    assert 'value="넷플릭스" data-amount' in html and "selected" in html


def test_add_from_finder_needs_login(client):
    r = client.get("/subscriptions/new?name=스픽", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"

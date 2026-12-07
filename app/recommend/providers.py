"""구독별 '이번 주 추천' Provider.

카테고리마다 RecommendationProvider 하나를 둔다. 지금은 data.json의 예시(큐레이션) 데이터를
쓰는 StaticProvider뿐이지만, 나중에 외부 API(예: 영상 → TMDB)로 바꾸려면 같은 Protocol을
구현한 클래스를 만들어 get_recommender()에 끼우기만 하면 된다.
"""
import json
import os
from datetime import date
from pathlib import Path
from typing import Protocol

from ..models import Subscription

DATA_FILE = Path(__file__).with_name("data.json")
# 추천 이미지(포스터 등) 폴더. data.json 의 "image": "video-1.jpg" → /static/recommend/video-1.jpg
IMAGE_DIR = Path(__file__).resolve().parent.parent / "static" / "recommend"
IMAGE_URL = "/static/recommend/"
TOP_N = 5

# 카테고리 이름(사용자가 바꿀 수 있음)보다 서비스 이름이 더 정확한 경우
NAME_KIND = {"배민클럽": "delivery", "배달의민족": "delivery", "요기요": "delivery",
             "쿠팡 와우": "shopping", "쿠팡": "shopping", "네이버플러스": "shopping"}
# 카테고리 이름에 이 단어가 들어 있으면 해당 종류로 본다 (앞에 있을수록 우선)
CATEGORY_KIND = [("배달", "delivery"), ("쇼핑", "shopping"), ("영상", "video"), ("OTT", "video"),
                 ("AI", "ai"), ("클라우드", "cloud"), ("음악", "music")]
# 화면에서 어떤 모양으로 그릴지
DISPLAY = {"video": "rank", "delivery": "grid", "ai": "prompt", "shopping": "check",
           "cloud": "tip", "music": "tip", "generic": "tip"}


class RecommendationUnavailable(Exception):
    """외부 API 장애·미설정 등으로 추천을 만들 수 없을 때."""


def kind_of(sub: Subscription) -> str:
    if sub.name in NAME_KIND:
        return NAME_KIND[sub.name]
    for word, kind in CATEGORY_KIND:
        if word.lower() in (sub.category or "").lower():
            return kind
    return "generic"


def week_key(today: date) -> tuple[int, int]:
    iso = today.isocalendar()
    return iso[0], iso[1]


def rotate(items: list, today: date, n: int = TOP_N) -> list:
    """ISO 주차마다 시작 위치를 한 칸씩 옮겨 n개를 고른다. 같은 주에는 항상 같은 결과."""
    if not items:
        return []
    year, week = week_key(today)
    start = (year * 53 + week) % len(items)
    return [items[(start + i) % len(items)] for i in range(min(n, len(items)))]


class RecommendationProvider(Protocol):
    source: str   # 데이터 출처 표시용: "static" | "tmdb" ...

    def recommend(self, sub: Subscription, today: date) -> dict:
        """{"title": str, "items": [{"title", "desc"?, "prompt"?}...]} 를 돌려준다."""
        ...


def image_url(name: str | None) -> str | None:
    """이미지 파일이 실제로 있을 때만 URL. 없으면 None → 화면에서 대체 타일을 그린다."""
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    return IMAGE_URL + name if (IMAGE_DIR / name).is_file() else None


class StaticProvider:
    """data.json 의 데이터를 보여 준다. 순위(fixed=true)는 적힌 순서 그대로, 나머지는 주차별로 돌려 가며."""
    source = "static"

    def __init__(self, kind: str, data: dict):
        self.kind = kind
        self.data = data[kind]

    def recommend(self, sub: Subscription, today: date) -> dict:
        items = self.data["items"]
        picked = items[:TOP_N] if self.data.get("fixed") else rotate(items, today)
        return {"title": self.data["title"],
                "items": [{**it, "image": image_url(it.get("image"))} if "image" in it else it
                          for it in picked]}


class TmdbVideoProvider:
    """영상 추천을 TMDB 같은 외부 API에서 받아오기 위한 자리.

    RECOMMEND_VIDEO_BACKEND=tmdb 로 켤 수 있지만 아직 실제 호출은 구현하지 않았다.
    구현할 때: httpx.AsyncClient 로 /trending/tv/week 호출 → 캐시 → 실패하면 RecommendationUnavailable.
    """
    source = "tmdb"

    def __init__(self, api_key: str | None):
        self.api_key = api_key

    def recommend(self, sub: Subscription, today: date) -> dict:
        if not self.api_key:
            raise RecommendationUnavailable("TMDB_API_KEY가 설정되지 않았어요.")
        raise RecommendationUnavailable("TMDB 연동은 아직 준비 중이에요.")


def load_data() -> dict:
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


class Recommender:
    """구독 → 알맞은 Provider 를 골라 추천을 만든다."""

    def __init__(self, providers: dict[str, RecommendationProvider]):
        self.providers = providers

    def for_subscription(self, sub: Subscription, today: date) -> tuple[str, RecommendationProvider, dict]:
        kind = kind_of(sub)
        provider = self.providers.get(kind) or self.providers["generic"]
        return kind, provider, provider.recommend(sub, today)


def build_recommender(video_backend: str | None = None) -> Recommender:
    data = load_data()
    providers: dict[str, RecommendationProvider] = {
        k: StaticProvider(k, data) for k in DISPLAY}
    backend = (video_backend or os.getenv("RECOMMEND_VIDEO_BACKEND", "static")).lower()
    if backend == "tmdb":
        providers["video"] = TmdbVideoProvider(os.getenv("TMDB_API_KEY"))
    return Recommender(providers)


_default: Recommender | None = None


def get_recommender() -> Recommender:
    """FastAPI 의존성. 테스트에서는 app.dependency_overrides 로 바꿔 끼운다."""
    global _default
    if _default is None:
        _default = build_recommender()
    return _default

"""구독 찾기: 목적("영어 공부")이나 작품("오징어 게임")으로 맞는 구독 서비스를 찾는다.

외부 API 없이 팀이 정리한 data.json 에서 키워드로 찾는다. 추천 기능(recommend/providers.py)과 같은
구조로, FinderProvider(Protocol)를 구현한 클래스를 get_finder() 의존성으로 끼운다.
나중에 작품 검색을 외부 API로 바꾸려면 같은 Protocol 을 구현한 클래스를 만들면 된다.
"""
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Protocol
from urllib.parse import urlencode

from ..presets import PRESETS
from ..schemas.finder import FinderItem, FinderResult, FinderTitle

DATA_FILE = Path(__file__).with_name("data.json")
MAX_ITEMS = 6

# 점수: 작품 이름이 맞으면 가장 높고, 서비스 이름 > 목적 키워드 > 카테고리 순
SCORE_TITLE, SCORE_NAME, SCORE_TAG, SCORE_CATEGORY = 100, 90, 60, 40


def norm(text: str) -> str:
    """대소문자·띄어쓰기·문장부호를 무시하고 비교하려고 글자와 숫자만 남긴다."""
    return re.sub(r"[^0-9a-z가-힣]", "", text.lower())


def matches(query: str, word: str) -> bool:
    """정규화한 검색어 안에 단어가 들어 있거나, 검색어(2글자 이상)가 단어의 일부일 때."""
    w = norm(word)
    if not w or not query:
        return False
    return w in query or (len(query) >= 2 and query in w)


def josa(word: str) -> str:
    """'을/를' 고르기: 마지막 글자에 받침이 있으면 '을'. 한글이 아니면(영문·숫자) '를'로 둔다."""
    ch = word.rstrip()[-1:]
    if "가" <= ch <= "힣":
        return "을" if (ord(ch) - 0xAC00) % 28 else "를"
    return "를"


def add_url(svc: dict) -> str:
    """결과 카드의 '내 구독에 추가' 주소. 서비스 목록(presets)에 있으면 그 서비스를 고른 채로,
    없으면 이름·금액·카테고리를 미리 채운 '직접 입력' 폼으로 보낸다."""
    preset = svc.get("preset")
    if preset in PRESETS:
        return "/subscriptions/new?" + urlencode({"preset": preset})
    return "/subscriptions/new?" + urlencode(
        {"name": svc["name"], "amount": svc["price"], "category": svc["category"]})


class FinderProvider(Protocol):
    source: str

    async def search(self, query: str) -> FinderResult:
        ...


class StaticFinder:
    """data.json 에서 찾는다. 결과는 점수 → 팀 평가 → 가격(싼 순) 순서."""
    source = "static"

    def __init__(self, data: dict):
        self.data = data
        self.services = {s["id"]: s for s in data["services"]}

    def empty(self, query: str) -> FinderResult:
        d = self.data
        return FinderResult(query=query, price_date=d["price_date"], price_note=d["price_note"],
                            rating_note=d["rating_note"], suggestions=d["suggestions"])

    async def search(self, query: str) -> FinderResult:
        result = self.empty(query.strip())
        q = norm(query)
        if not q:
            return result
        found: dict[str, tuple[int, list[str]]] = {}

        def hit(sid: str, score: int, reason: str) -> None:
            best, reasons = found.get(sid, (0, []))
            if reason in reasons:
                return
            reasons.append(reason)
            # 가장 높은 이유의 점수 + 이유가 하나 늘 때마다 5점 (예: '음악' 키워드 + 음악 카테고리)
            found[sid] = (max(best, score) + (5 if len(reasons) > 1 else 0), reasons)

        # 1) 작품 이름 (별칭 포함)
        for t in self.data["titles"]:
            if any(matches(q, name) for name in [t["title"], *t["aliases"]]):
                names = [self.services[sid]["name"] for sid in t["services"]]
                result.titles.append(FinderTitle(title=t["title"], kind=t["kind"], services=names))
                for sid in t["services"]:
                    hit(sid, SCORE_TITLE, f"{t['kind']} '{t['title']}'{josa(t['title'])} 볼 수 있어요")

        # 2) 서비스 이름, 목적 키워드(tags), 카테고리
        for sid, s in self.services.items():
            if matches(q, s["name"]):
                hit(sid, SCORE_NAME, "이름이 맞아요")
            tags = [tag for tag in s["tags"] if matches(q, tag)]
            if tags:
                # 긴 키워드가 맞을수록 더 구체적인 결과라서 점수를 조금 더 준다
                # (검색어가 키워드의 일부일 때는 검색어 길이만큼만: "드라마"로 "해외 드라마"가 앞서지 않게)
                best = max(tags, key=lambda x: min(len(norm(x)), len(q)))
                hit(sid, SCORE_TAG + min(len(norm(best)), len(q)), f"'{best}'에 맞는 서비스예요")
            if matches(q, s["category"]):
                hit(sid, SCORE_CATEGORY, f"{s['category']} 카테고리예요")

        order = sorted(found, key=lambda sid: (-found[sid][0], -(self.services[sid]["rating"] or 0),
                                               self.services[sid]["price"]))
        for sid in order[:MAX_ITEMS]:
            s = self.services[sid]
            result.items.append(FinderItem(
                id=sid, name=s["name"], category=s["category"], price=s["price"], plan=s["plan"],
                rating=s.get("rating"), desc=s["desc"], reasons=found[sid][1], add_url=add_url(s)))
        return result


def load_data(path: Path = DATA_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache
def get_finder() -> FinderProvider:
    """FastAPI 의존성. 테스트에서는 app.dependency_overrides[get_finder] 로 바꿔 끼운다."""
    return StaticFinder(load_data())

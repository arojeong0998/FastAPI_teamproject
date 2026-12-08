"""일지 타입. 일지를 쓸 때 타입(영상, AI …)을 고르면 그 타입의 양식이 나온다.

타입(category) → 양식(kind)
- 영상       → ott      : 본 작품명, 별점, 감상평, 본 날짜
- AI         → ai       : 제목, 프롬프트, 결과 메모
- 언어 학습  → language : 표현, 뜻, 예문
- 그 밖      → basic    : 제목, 메모
"""
from typing import Literal

Kind = Literal["ott", "ai", "language", "basic"]

# 화면의 타입 목록(드롭다운·탭 순서)
TYPES: dict[str, Kind] = {"영상": "ott", "AI": "ai", "언어 학습": "language", "음악": "basic",
                          "쇼핑·배달": "basic", "클라우드": "basic", "기타": "basic"}
ALL_TAB = "전체"
KIND_LABEL = {"ott": "감상 일지", "ai": "프롬프트 일지", "language": "표현 노트", "basic": "메모"}
# 서비스 이름 추천 목록을 만들 때, 구독 찾기 데이터(finder/data.json)의 어떤 카테고리를 볼지
FINDER_CATEGORY = {"영상": "영상", "AI": "AI", "언어 학습": "교육", "음악": "음악",
                   "쇼핑·배달": "쇼핑·배달", "클라우드": "클라우드"}


def kind_of(category: str) -> Kind:
    return TYPES.get(category, "basic")


def tab_order(found: set[str]) -> list[str]:
    """정해 둔 타입은 항상 보여 주고, 예전 기록에서 온 그 밖의 카테고리는 뒤에 붙인다."""
    fixed = [t for t in TYPES if t != "기타"]
    extra = sorted(t for t in found if t not in TYPES)
    return fixed + extra + ["기타"]


# ---------- 예전 구독(구독에 붙어 있던 일지)을 타입으로 바꾸기 ----------
# 카테고리 이름은 사용자가 바꿀 수 있으니 서비스 이름을 먼저 본다
NAME_TYPE = {"스픽": "언어 학습", "듀오링고": "언어 학습", "말해보카": "언어 학습",
             "ChatGPT": "AI", "Claude": "AI", "Gemini": "AI", "뤼튼": "AI", "유튜브 프리미엄": "영상"}
CATEGORY_WORDS = [("영상", "영상"), ("ott", "영상"), ("ai", "AI"), ("언어", "언어 학습"),
                  ("어학", "언어 학습"), ("영어", "언어 학습"), ("교육", "언어 학습")]


def type_for_subscription(name: str, category: str | None) -> str:
    """구독 이름·카테고리로 일지 타입 추측 (기존 기록 옮길 때, 새 기록의 기본 타입 고를 때)."""
    if name in NAME_TYPE:
        return NAME_TYPE[name]
    cat = (category or "").strip()
    for word, t in CATEGORY_WORDS:
        if word in cat.lower():
            return t
    return cat if cat in TYPES else (cat or "기타")

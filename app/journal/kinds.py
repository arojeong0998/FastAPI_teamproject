"""구독 → 일지 타입 정하기. 타입마다 기록하는 칸이 다르다.

- ott      : 본 작품명, 별점, 감상평, 본 날짜        (영상·OTT 구독)
- ai       : 프롬프트, 용도(태그), 결과 메모          (생성형 AI 구독)
- language : 표현, 뜻, 예문                           (언어 학습 구독)
- basic    : 제목, 메모                               (그 밖의 구독)
"""
from typing import Literal

from ..models import Subscription

Kind = Literal["ott", "ai", "language", "basic"]

# 카테고리 이름은 사용자가 바꿀 수 있으니 서비스 이름을 먼저 본다
NAME_KIND: dict[str, Kind] = {"스픽": "language", "듀오링고": "language", "말해보카": "language",
                              "ChatGPT": "ai", "Claude": "ai", "Gemini": "ai", "뤼튼": "ai",
                              "유튜브 프리미엄": "ott"}
# 카테고리에 이 단어가 들어 있으면 해당 타입 (앞에 있을수록 우선)
CATEGORY_KIND: list[tuple[str, Kind]] = [("영상", "ott"), ("ott", "ott"), ("ai", "ai"),
                                         ("언어", "language"), ("어학", "language"),
                                         ("영어", "language"), ("교육", "language")]

KIND_LABEL = {"ott": "감상 일지", "ai": "프롬프트 일지", "language": "표현 노트", "basic": "메모"}


def journal_kind(sub: Subscription) -> Kind:
    if sub.name in NAME_KIND:
        return NAME_KIND[sub.name]
    cat = (sub.category or "").lower()
    for word, kind in CATEGORY_KIND:
        if word in cat:
            return kind
    return "basic"

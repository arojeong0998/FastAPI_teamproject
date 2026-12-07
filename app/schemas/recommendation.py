from typing import Literal

from pydantic import BaseModel


class RecItem(BaseModel):
    rank: int | None = None
    title: str
    desc: str | None = None
    prompt: str | None = None     # 생성형 AI: 복사해서 바로 쓸 프롬프트
    image: str | None = None      # 포스터 등 이미지 URL (/static/recommend/...). 없으면 화면에서 대체 타일


class RecGroup(BaseModel):
    subscription_id: int
    name: str
    category: str
    kind: Literal["video", "delivery", "ai", "shopping", "cloud", "music", "generic"]
    display: Literal["rank", "grid", "chip", "prompt", "check", "tip"]
    title: str
    week: str                      # 예: "2026년 49주차"
    source: str                    # "static" = 예시 데이터
    items: list[RecItem] = []
    error: str | None = None       # 외부 API 실패 등으로 이 구독의 추천만 못 불러온 경우

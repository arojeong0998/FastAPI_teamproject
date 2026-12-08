from pydantic import BaseModel, Field


class FinderItem(BaseModel):
    id: str
    name: str
    category: str
    price: int = Field(ge=0, description="월 참고 가격(원)")
    plan: str
    rating: float | None = Field(None, ge=0, le=5, description="팀 평가 (5점 만점)")
    desc: str
    reasons: list[str] = []        # 왜 이 서비스가 나왔는지 (예: "'오징어 게임'을 볼 수 있어요")
    add_url: str                   # 구독 추가 폼으로 바로 가는 주소


class FinderTitle(BaseModel):
    title: str
    kind: str                      # 드라마 | 영화 | 예능
    services: list[str]            # 볼 수 있는 서비스 이름


class FinderResult(BaseModel):
    query: str
    price_date: str                # 가격 기준일
    price_note: str
    rating_note: str
    titles: list[FinderTitle] = []
    items: list[FinderItem] = []
    suggestions: list[str] = []    # 검색어 예시 (검색창 아래, 결과가 없을 때)

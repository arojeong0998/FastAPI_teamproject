"""구독 일지 입력 검증. 타입마다 Pydantic 스키마를 따로 둔다.

폼 값은 문자열로 들어오므로 여기서 숫자·날짜·태그 목록으로 바뀌고, 범위를 벗어나면 ValidationError.
to_record() 는 DB에 넣을 (대표 제목, 날짜, 타입별 JSON) 으로 바꾼다.
"""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class JournalBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    @field_validator("*", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        # 빈 칸("")은 '입력 안 함'으로 본다 → 필수 칸이면 missing 오류, 선택 칸이면 None
        return None if isinstance(v, str) and not v.strip() else v

    def to_record(self) -> tuple[str, date | None, dict]:
        """(대표 제목, 날짜, 타입별 data). 날짜가 None 이면 작성일(수정 때는 원래 날짜)을 쓴다."""
        raise NotImplementedError


class OttEntryIn(JournalBase):
    title: str = Field(min_length=1, max_length=100)            # 본 작품명
    rating: int = Field(ge=1, le=5)                             # 별점 1~5
    review: str | None = Field(None, max_length=1000)           # 감상평
    watched_on: date = Field(default_factory=date.today)        # 본 날짜

    @field_validator("watched_on", mode="before")
    @classmethod
    def default_today(cls, v):
        return date.today() if v is None or (isinstance(v, str) and not v.strip()) else v

    @field_validator("watched_on")
    @classmethod
    def not_future(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("본 날짜는 오늘까지만 고를 수 있어요")
        return v

    def to_record(self):
        return self.title, self.watched_on, {"rating": self.rating, "review": self.review or ""}


class AiEntryIn(JournalBase):
    prompt: str = Field(min_length=1, max_length=2000)          # 쓴 프롬프트
    tags: list[str] = Field(default_factory=list, max_length=5)  # 용도·태그 (쉼표로 구분해 입력)
    result: str | None = Field(None, max_length=1000)           # 결과 메모

    @field_validator("tags", mode="before")
    @classmethod
    def split_tags(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            v = v.split(",")
        seen = []
        for t in (str(x).strip().lstrip("#") for x in v):
            if t and t not in seen:
                seen.append(t)
        return seen

    @field_validator("tags")
    @classmethod
    def tag_length(cls, v: list[str]) -> list[str]:
        if any(len(t) > 20 for t in v):
            raise ValueError("태그는 20자 이하로 써 주세요")
        return v

    def to_record(self):
        head = self.prompt.splitlines()[0]
        title = head if len(head) <= 60 else head[:59] + "…"
        return title, None, {"prompt": self.prompt, "tags": self.tags, "result": self.result or ""}


class LanguageEntryIn(JournalBase):
    expression: str = Field(min_length=1, max_length=200)       # 표현
    meaning: str = Field(min_length=1, max_length=200)          # 뜻
    example: str | None = Field(None, max_length=500)           # 예문

    def to_record(self):
        return self.expression, None, {"meaning": self.meaning, "example": self.example or ""}


class BasicEntryIn(JournalBase):
    title: str = Field(min_length=1, max_length=100)
    memo: str | None = Field(None, max_length=1000)

    def to_record(self):
        return self.title, None, {"memo": self.memo or ""}


SCHEMAS: dict[str, type[JournalBase]] = {
    "ott": OttEntryIn, "ai": AiEntryIn, "language": LanguageEntryIn, "basic": BasicEntryIn}


def parse_entry(kind: str, raw: dict) -> JournalBase:
    """타입에 맞는 스키마로 검증한다. 잘못된 값이면 pydantic.ValidationError."""
    return SCHEMAS[kind].model_validate(raw)


class JournalEntryOut(BaseModel):
    """JSON API 응답 (Swagger 표시용)."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: Literal["ott", "ai", "language", "basic"]
    title: str
    entry_date: date
    data: dict
    created_at: datetime

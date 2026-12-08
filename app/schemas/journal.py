"""구독 일지 입력 검증. 타입마다 Pydantic 스키마를 따로 둔다.

폼 값은 문자열로 들어오므로 여기서 숫자·날짜로 바뀌고, 범위를 벗어나면 ValidationError.
to_record() 는 DB에 넣을 (대표 제목, 날짜, 타입별 JSON) 으로 바꾼다.
"""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class JournalBase(BaseModel):
    """모든 타입 공통: 어느 서비스에서 남긴 기록인지 (목록에서 고르거나 직접 입력)."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    service: str = Field(min_length=1, max_length=50)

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
    title: str = Field(min_length=1, max_length=60)             # 제목 (목록·통합 조회에 보이는 이름)
    prompt: str = Field(min_length=1, max_length=2000)          # 쓴 프롬프트
    result: str | None = Field(None, max_length=1000)           # 결과 메모

    def to_record(self):
        return self.title, None, {"prompt": self.prompt, "result": self.result or ""}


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


def prompt_title(prompt: str, limit: int = 30) -> str:
    """제목 칸이 생기기 전에 저장된 AI 일지용 임시 제목: 프롬프트 첫 줄 앞부분."""
    head = (prompt or "").strip().splitlines()[0] if (prompt or "").strip() else "제목 없음"
    return head if len(head) <= limit else head[:limit - 1] + "…"


def parse_entry(kind: str, raw: dict) -> JournalBase:
    """타입에 맞는 스키마로 검증한다. 잘못된 값이면 pydantic.ValidationError."""
    return SCHEMAS[kind].model_validate(raw)


class JournalEntryOut(BaseModel):
    """JSON API 응답 (Swagger 표시용)."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    category: str
    kind: Literal["ott", "ai", "language", "basic"]
    service: str
    title: str
    entry_date: date
    data: dict
    created_at: datetime

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SubscriptionIn(BaseModel):
    """구독 추가·수정 폼 입력. 잘못된 값은 여기서 걸러진다."""
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=50)
    amount: int = Field(ge=0, le=10_000_000)
    cycle: Literal["month", "year"] = "month"
    category: str = Field(default="기타", max_length=20)
    shared_count: int = Field(default=1, ge=1, le=20)
    started_at: date | None = None   # 가입일
    cancel_on: date | None = None    # 해지 예정일 (선택)
    cancel_url: str | None = Field(default=None, max_length=500)

    @field_validator("started_at", "cancel_on", "cancel_url", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("category", mode="before")
    @classmethod
    def default_category(cls, v):
        return "기타" if v is None or not str(v).strip() else v

    @field_validator("started_at")
    @classmethod
    def reasonable_date(cls, v: date | None) -> date | None:
        if v is not None and not (date(2000, 1, 1) <= v <= date.today() + timedelta(days=365)):
            raise ValueError("가입일이 너무 이르거나 늦어요")
        return v

    @field_validator("cancel_on")
    @classmethod
    def cancel_on_range(cls, v: date | None) -> date | None:
        if v is not None and v > date.today() + timedelta(days=3650):
            raise ValueError("해지 예정일이 너무 멀어요")
        return v

    @field_validator("cancel_url")
    @classmethod
    def http_only(cls, v: str | None) -> str | None:
        # javascript: 같은 주소가 링크로 들어가지 않도록 http(s)만 허용
        if v is not None and not v.startswith(("http://", "https://")):
            raise ValueError("http:// 또는 https:// 로 시작해야 해요")
        return v

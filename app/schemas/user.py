from pydantic import BaseModel, ConfigDict, Field, field_validator


PASSWORD_MIN = 8


class UserAuth(BaseModel):
    """로그인 폼 입력. (기존 계정도 로그인할 수 있게 길이 제한은 가입 때만 검사)"""
    model_config = ConfigDict(str_strip_whitespace=True)

    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        # A@a.com 과 a@a.com 을 같은 계정으로 취급
        return v.lower()


class SignupIn(UserAuth):
    """회원가입 폼 입력: 비밀번호 8자 이상."""
    password: str = Field(min_length=PASSWORD_MIN, max_length=128)


class BudgetIn(BaseModel):
    monthly_budget: int | None = Field(default=None, ge=0, le=100_000_000)

    @field_validator("monthly_budget", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        return None if v in ("", None) else v

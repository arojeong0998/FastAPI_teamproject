"""라우터들이 같이 쓰는 의존성과 화면 렌더링 헬퍼."""
import os
from datetime import date

from fastapi import Depends, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .schemas.journal import prompt_title

tpl = Jinja2Templates(directory="app/templates")
# CSS를 고치면 주소가 바뀌도록(?v=수정시각) 해서 브라우저가 예전 CSS를 캐시로 쓰지 않게 한다.
tpl.env.globals["css_v"] = int(os.path.getmtime("app/static/style.css"))
# 제목 칸이 생기기 전에 저장된 AI 일지는 프롬프트 앞부분을 임시 제목으로 보여 준다
tpl.env.globals["prompt_title"] = prompt_title


def go(url: str) -> RedirectResponse:
    # POST 처리 후 GET 화면으로 보내는 PRG 패턴 (303 See Other)
    return RedirectResponse(url, 303)


def current_user(request: Request, s: Session = Depends(get_db)) -> User | None:
    uid = request.session.get("uid")
    return s.get(User, uid) if uid else None


def flash(request: Request, msg: str) -> None:
    request.session["flash"] = msg


def page(request: Request, name: str, user: User | None, status_code: int = 200, **ctx):
    msg = request.session.pop("flash", None)
    return tpl.TemplateResponse(
        request, name, {"user": user, "today": date.today(), "flash": msg, **ctx},
        status_code=status_code)


FIELD_LABELS = {
    "email": "이메일", "password": "비밀번호", "name": "서비스명", "amount": "금액",
    "cycle": "결제 주기", "category": "카테고리", "shared_count": "함께 내는 인원 수",
    "started_at": "가입일", "cancel_on": "해지 예정일", "cancel_url": "해지 페이지 주소",
    "monthly_budget": "월 예산",
    # 구독 일지
    "service": "서비스", "title": "제목", "rating": "별점", "review": "감상평", "watched_on": "본 날짜",
    "prompt": "프롬프트", "result": "결과 메모",
    "expression": "표현", "meaning": "뜻", "example": "예문", "memo": "메모",
}


def error_message(e: ValidationError) -> str:
    """Pydantic 검증 오류를 사용자에게 보여줄 한국어 문장으로 바꾼다."""
    fields = []
    for err in e.errors():
        key = str(err["loc"][0]) if err["loc"] else ""
        if key == "password" and err["type"] == "string_too_short":
            return f"비밀번호는 {err['ctx']['min_length']}자 이상으로 입력해 주세요."
        label = FIELD_LABELS.get(key, key)
        if label not in fields:
            fields.append(label)
    return ", ".join(fields) + " 값을 다시 확인해 주세요."

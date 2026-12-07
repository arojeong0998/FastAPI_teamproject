from fastapi import APIRouter, Depends, Form, Request
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..cruds import user as user_crud
from ..db import get_db
from ..deps import error_message, go, page
from ..schemas.user import SignupIn, UserAuth

router = APIRouter(tags=["auth"])


def auth_page(request: Request, mode: str, error: str | None = None, status_code: int = 200):
    return page(request, "auth.html", None, status_code=status_code, mode=mode, error=error)


@router.get("/signup")
def signup_form(request: Request):
    return auth_page(request, "signup")


@router.get("/login")
def login_form(request: Request):
    return auth_page(request, "login")


@router.post("/signup")
def signup(request: Request, email: str = Form(""), password: str = Form(""),
           s: Session = Depends(get_db)):
    try:
        data = SignupIn(email=email, password=password)
    except ValidationError as e:
        return auth_page(request, "signup", error_message(e), 400)
    if user_crud.get_by_email(s, data.email):
        return auth_page(request, "signup", "이미 가입된 이메일이에요.", 400)
    user = user_crud.create_user(s, data)
    request.session["uid"] = user.id
    return go("/dashboard")


@router.post("/login")
def login(request: Request, email: str = Form(""), password: str = Form(""),
          s: Session = Depends(get_db)):
    try:
        user = user_crud.authenticate(s, UserAuth(email=email, password=password))
    except ValidationError:
        user = None
    if not user:
        return auth_page(request, "login", "이메일 또는 비밀번호가 맞지 않아요.", 400)
    request.session["uid"] = user.id
    return go("/dashboard")


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return go("/")

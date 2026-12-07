from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import User
from ..schemas.user import SignupIn, UserAuth
from ..security import hash_pw, verify_pw


def get_by_email(s: Session, email: str) -> User | None:
    return s.scalar(select(User).where(User.email == email))


def create_user(s: Session, data: SignupIn, **extra) -> User:
    user = User(email=data.email, password_hash=hash_pw(data.password), **extra)
    s.add(user)
    s.commit()
    return user


def authenticate(s: Session, data: UserAuth) -> User | None:
    user = get_by_email(s, data.email)
    return user if user and verify_pw(data.password, user.password_hash) else None


def set_budget(s: Session, user: User, budget: int | None) -> None:
    user.monthly_budget = budget
    s.commit()


def delete_user(s: Session, user: User) -> None:
    s.delete(user)  # cascade로 구독과 가격 이력도 같이 삭제
    s.commit()

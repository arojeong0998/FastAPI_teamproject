import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./dev.db")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def migrate(eng=None) -> None:
    """예전 DB(다음 결제일 컬럼만 있는 subscriptions 테이블)에 가입일 컬럼을 추가한다.
    예전에 입력한 '다음 결제일'은 결제 기준일로 그대로 옮겨서 D-day가 이어지게 한다."""
    eng = eng or engine
    insp = inspect(eng)
    if "subscriptions" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("subscriptions")}
    if "started_at" in cols:
        return
    with eng.begin() as conn:
        conn.execute(text("ALTER TABLE subscriptions ADD COLUMN started_at DATE"))
        if "next_billing_date" in cols:
            conn.execute(text("UPDATE subscriptions SET started_at = next_billing_date"))


def get_db():
    """요청마다 DB 세션을 열고, 응답이 끝나면 닫는 의존성."""
    with Session() as s:
        yield s

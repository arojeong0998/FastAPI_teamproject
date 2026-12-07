import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./dev.db")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


# 기존 DB에 없을 수 있는 칸: (컬럼 이름, SQL 타입)
NEW_COLUMNS = [("started_at", "DATE"), ("cancel_on", "DATE"), ("cancel_notified_at", "TIMESTAMP")]


def migrate(eng=None) -> None:
    """예전 DB의 subscriptions 테이블에 새로 생긴 칸을 추가한다 (데이터는 지우지 않음).
    - started_at(가입일): 예전에 입력한 '다음 결제일'을 결제 기준일로 옮겨서 D-day가 이어지게 한다.
    - cancel_on / cancel_notified_at: 해지 알림 메일용, 처음엔 비어 있음."""
    eng = eng or engine
    insp = inspect(eng)
    if "subscriptions" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("subscriptions")}
    with eng.begin() as conn:
        for name, sql_type in NEW_COLUMNS:
            if name in cols:
                continue
            conn.execute(text(f"ALTER TABLE subscriptions ADD COLUMN {name} {sql_type}"))
            if name == "started_at" and "next_billing_date" in cols:
                conn.execute(text("UPDATE subscriptions SET started_at = next_billing_date"))


def get_db():
    """요청마다 DB 세션을 열고, 응답이 끝나면 닫는 의존성."""
    with Session() as s:
        yield s

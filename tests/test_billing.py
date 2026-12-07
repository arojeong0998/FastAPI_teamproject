from datetime import date

from sqlalchemy import create_engine, inspect, text

from app.billing import add_months, next_billing
from app.db import migrate


def test_add_months_clamps_month_end():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)   # 윤년
    assert add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)
    assert add_months(date(2026, 3, 10), -6) == date(2025, 9, 10)


def test_next_billing_monthly():
    today = date(2026, 12, 7)
    assert next_billing(date(2026, 3, 10), "month", today) == date(2026, 12, 10)
    assert next_billing(date(2026, 3, 5), "month", today) == date(2027, 1, 5)
    assert next_billing(date(2026, 3, 7), "month", today) == date(2026, 12, 7)    # 오늘이 결제일
    assert next_billing(date(2026, 12, 7), "month", today) == date(2027, 1, 7)    # 오늘 가입 → 다음 달
    assert next_billing(date(2026, 1, 31), "month", today) == date(2026, 12, 31)  # 31일 기준 유지


def test_next_billing_yearly_and_future():
    today = date(2026, 12, 7)
    assert next_billing(date(2024, 3, 1), "year", today) == date(2027, 3, 1)
    assert next_billing(date(2025, 12, 20), "year", today) == date(2026, 12, 20)
    assert next_billing(date(2027, 1, 1), "month", today) == date(2027, 1, 1)     # 미래 가입일


def test_migrate_old_db_keeps_billing_day(tmp_path):
    # 예전 스키마: next_billing_date 컬럼만 있음
    eng = create_engine(f"sqlite:///{tmp_path}/old.db")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE subscriptions (id INTEGER PRIMARY KEY, next_billing_date DATE)"))
        c.execute(text("INSERT INTO subscriptions VALUES (1, '2026-12-20')"))
    migrate(eng)
    assert "started_at" in {col["name"] for col in inspect(eng).get_columns("subscriptions")}
    with eng.connect() as c:
        assert c.execute(text("SELECT started_at FROM subscriptions")).scalar() == "2026-12-20"
    migrate(eng)   # 두 번 실행해도 문제없음

"""예전 일지(구독에 붙어 있던 journal_entries 테이블)를 새 journals 테이블로 옮긴다.

서버가 시작될 때 create_all → migrate() 다음에 한 번 불린다.
- 새 테이블이 비어 있을 때만 옮긴다 (여러 번 시작해도 중복으로 들어가지 않음)
- 구독 정보에서 사용자, 타입, 서비스 이름을 채워 넣는다
- 예전 테이블은 지우지 않고 그대로 둔다 (되돌릴 수 있게)
"""
import json

from sqlalchemy import inspect, text

from .kinds import kind_of, type_for_subscription

OLD_TABLE = "journal_entries"


def migrate_journal(eng) -> int:
    """옮긴 기록 수를 돌려준다."""
    tables = inspect(eng).get_table_names()
    if OLD_TABLE not in tables or "journals" not in tables:
        return 0
    with eng.begin() as conn:
        if conn.execute(text("SELECT COUNT(*) FROM journals")).scalar():
            return 0
        rows = conn.execute(text(
            f"SELECT j.title, j.entry_date, j.data, j.created_at, j.updated_at, j.kind, "
            f"s.user_id, s.name, s.category FROM {OLD_TABLE} j "
            f"JOIN subscriptions s ON s.id = j.subscription_id ORDER BY j.id")).all()
        for r in rows:
            data = json.loads(r.data) if isinstance(r.data, str) else (r.data or {})
            category = type_for_subscription(r.name, r.category)
            kind = kind_of(category) if category in ("영상", "AI", "언어 학습") else r.kind
            conn.execute(text(
                "INSERT INTO journals (user_id, category, kind, service, title, entry_date, data, "
                "created_at, updated_at) VALUES (:u, :c, :k, :sv, :t, :d, :data, :ca, :ua)"),
                {"u": r.user_id, "c": category, "k": kind, "sv": r.name, "t": r.title or "",
                 "d": r.entry_date, "data": json.dumps(data, ensure_ascii=False),
                 "ca": r.created_at, "ua": r.updated_at})
    return len(rows)

"""구독 일지: 타입 정하기, 타입별 검증, 작성·수정·삭제, 소유권, 구독 삭제 시 정리, 기존 DB 호환."""
from datetime import date, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, select, text

from app.journal.kinds import journal_kind
from app.models import JournalEntry, Subscription
from app.schemas.journal import AiEntryIn, OttEntryIn, parse_entry


def sub_id(db_session, name):
    with db_session() as s:
        return s.scalar(select(Subscription.id).where(Subscription.name == name))


def entries(db_session):
    with db_session() as s:
        return list(s.scalars(select(JournalEntry).order_by(JournalEntry.id)))


@pytest.fixture
def netflix(login, add_sub, db_session):
    login()
    assert add_sub().status_code == 303          # 넷플릭스 · 영상
    return sub_id(db_session, "넷플릭스")


# ---------- 타입 정하기 ----------

@pytest.mark.parametrize("name,category,kind", [
    ("넷플릭스", "영상", "ott"), ("왓챠", "OTT", "ott"), ("ChatGPT", "AI", "ai"),
    ("Claude", "기타", "ai"), ("스픽", "교육", "language"), ("듀오링고", "기타", "language"),
    ("링글", "영어 회화", "language"), ("쿠팡 와우", "쇼핑·배달", "basic"), ("헬스장", "", "basic"),
])
def test_journal_kind(name, category, kind):
    assert journal_kind(Subscription(name=name, category=category)) == kind


# ---------- 타입별 스키마 ----------

def test_ott_schema():
    e = OttEntryIn(title=" 무빙 ", rating="5", review="", watched_on="")
    assert e.title == "무빙" and e.rating == 5 and e.review is None and e.watched_on == date.today()
    for bad in ({"title": "무빙", "rating": "6"}, {"title": "", "rating": "3"},
                {"title": "무빙", "rating": "3", "watched_on": (date.today() + timedelta(days=1)).isoformat()}):
        with pytest.raises(ValidationError):
            OttEntryIn(**bad)


def test_ai_schema_tags():
    e = AiEntryIn(prompt="회의록을 3줄로 요약해 줘\n- 결론 먼저", tags="#요약, 과제,요약, ")
    assert e.tags == ["요약", "과제"]
    title, day, data = e.to_record()
    assert title == "회의록을 3줄로 요약해 줘" and day is None and data["tags"] == ["요약", "과제"]
    with pytest.raises(ValidationError):
        AiEntryIn(prompt="x", tags="a,b,c,d,e,f")             # 태그 6개
    with pytest.raises(ValidationError):
        AiEntryIn(prompt="   ")


def test_language_and_basic_schema():
    assert parse_entry("language", {"expression": "break the ice", "meaning": "어색함을 깨다"}).example is None
    with pytest.raises(ValidationError):
        parse_entry("language", {"expression": "break the ice", "meaning": ""})
    assert parse_entry("basic", {"title": "메모", "memo": ""}).memo is None


# ---------- 화면: 작성 · 수정 · 삭제 ----------

def test_dashboard_has_journal_link(netflix, client):
    assert f'href="/subscriptions/{netflix}/journal"' in client.get("/dashboard").text


def test_ott_journal_flow(netflix, client, db_session):
    html = client.get(f"/subscriptions/{netflix}/journal").text
    assert "감상 일지" in html and 'name="rating"' in html and "아직 기록이 없어요" in html

    r = client.post(f"/subscriptions/{netflix}/journal", follow_redirects=False,
                    data={"title": "오징어 게임", "rating": "5", "review": "긴장감 최고", "watched_on": "2026-12-01"})
    assert r.status_code == 303 and r.headers["location"] == f"/subscriptions/{netflix}/journal"
    [e] = entries(db_session)
    assert (e.kind, e.title, e.entry_date, e.data) == ("ott", "오징어 게임", date(2026, 12, 1),
                                                       {"rating": 5, "review": "긴장감 최고"})
    html = client.get(f"/subscriptions/{netflix}/journal").text
    assert "오징어 게임" in html and "긴장감 최고" in html and "★★★★★" in html and "평균" in html

    # 수정: 칸이 채워진 폼 → 저장
    html = client.get(f"/subscriptions/{netflix}/journal/{e.id}/edit").text
    assert 'value="오징어 게임"' in html and "수정 저장" in html and 'value="5" checked' in html
    client.post(f"/subscriptions/{netflix}/journal/{e.id}",
                data={"title": "오징어 게임 3", "rating": "4", "review": "", "watched_on": "2026-12-02"})
    [e] = entries(db_session)
    assert e.title == "오징어 게임 3" and e.data["rating"] == 4 and e.entry_date == date(2026, 12, 2)

    # 삭제
    client.post(f"/subscriptions/{netflix}/journal/{e.id}/delete")
    assert entries(db_session) == []


def test_invalid_entry_shows_error_and_keeps_input(netflix, client, db_session):
    r = client.post(f"/subscriptions/{netflix}/journal", data={"title": "무빙", "rating": "9", "review": "재밌음"})
    assert r.status_code == 400 and "별점" in r.text and "재밌음" in r.text
    assert entries(db_session) == []


def test_ai_and_language_forms(login, add_sub, client, db_session):
    login()
    add_sub(name="ChatGPT", category="AI", amount="29000")
    add_sub(name="스픽", category="교육", amount="26875")
    ai, speak = sub_id(db_session, "ChatGPT"), sub_id(db_session, "스픽")

    assert 'name="prompt"' in client.get(f"/subscriptions/{ai}/journal").text
    client.post(f"/subscriptions/{ai}/journal", data={"prompt": "이력서 첨삭해 줘", "tags": "취업, 글쓰기", "result": "좋음"})
    html = client.get(f"/subscriptions/{ai}/journal").text
    assert "이력서 첨삭해 줘" in html and "#취업" in html and "자주 쓴 용도" in html

    assert 'name="expression"' in client.get(f"/subscriptions/{speak}/journal").text
    client.post(f"/subscriptions/{speak}/journal", data={"expression": "break the ice", "meaning": "어색함을 깨다",
                                                         "example": "Let's break the ice."})
    kinds = {(e.kind, e.title) for e in entries(db_session)}
    assert kinds == {("ai", "이력서 첨삭해 줘"), ("language", "break the ice")}


def test_html_is_escaped(netflix, client):
    client.post(f"/subscriptions/{netflix}/journal", data={"title": "<script>alert(1)</script>", "rating": "3"})
    html = client.get(f"/subscriptions/{netflix}/journal").text
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html


# ---------- 소유권 · 정리 ----------

def test_other_users_journal_is_blocked(netflix, client, login, db_session):
    client.post(f"/subscriptions/{netflix}/journal", data={"title": "비밀 기록", "rating": "3"})
    [e] = entries(db_session)
    client.post("/logout")
    login(email="b@test.com")                        # 다른 사람
    for url in (f"/subscriptions/{netflix}/journal", f"/subscriptions/{netflix}/journal/{e.id}/edit"):
        r = client.get(url, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/dashboard"
    client.post(f"/subscriptions/{netflix}/journal/{e.id}", data={"title": "해킹", "rating": "1"})
    client.post(f"/subscriptions/{netflix}/journal/{e.id}/delete")
    client.post(f"/subscriptions/{netflix}/journal", data={"title": "끼워넣기", "rating": "1"})
    assert [x.title for x in entries(db_session)] == ["비밀 기록"]
    assert client.get(f"/api/subscriptions/{netflix}/journal").status_code == 404


def test_entry_id_must_belong_to_subscription(login, add_sub, client, db_session):
    login()
    add_sub()
    add_sub(name="티빙", amount="9500")
    a, b = sub_id(db_session, "넷플릭스"), sub_id(db_session, "티빙")
    client.post(f"/subscriptions/{a}/journal", data={"title": "A", "rating": "3"})
    [e] = entries(db_session)
    r = client.get(f"/subscriptions/{b}/journal/{e.id}/edit", follow_redirects=False)
    assert r.status_code == 303                       # 다른 구독 주소로는 수정 화면이 안 열림


def test_deleting_subscription_removes_journal(netflix, client, db_session):
    client.post(f"/subscriptions/{netflix}/journal", data={"title": "A", "rating": "3"})
    client.post(f"/subscriptions/{netflix}/journal", data={"title": "B", "rating": "4"})
    assert len(entries(db_session)) == 2
    client.post(f"/subscriptions/{netflix}/delete")
    assert entries(db_session) == []


def test_journal_api(netflix, client):
    client.post(f"/subscriptions/{netflix}/journal", data={"title": "무빙", "rating": "4", "watched_on": "2026-11-30"})
    client.post(f"/subscriptions/{netflix}/journal", data={"title": "카지노", "rating": "5", "watched_on": "2026-12-03"})
    body = client.get(f"/api/subscriptions/{netflix}/journal").json()
    assert [x["title"] for x in body] == ["카지노", "무빙"]     # 최근 날짜 먼저
    assert body[0]["kind"] == "ott" and body[0]["data"]["rating"] == 5
    client.post("/logout")
    assert client.get(f"/api/subscriptions/{netflix}/journal").status_code == 401


# ---------- 기존 DB 호환 ----------

def test_existing_db_gets_new_table_without_losing_data(tmp_path):
    """예전 DB(일지 테이블 없음)에 create_all 을 다시 돌리면 새 테이블만 생기고 기존 데이터는 그대로."""
    from app.db import Base, migrate
    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(254), password_hash VARCHAR,"
                       " monthly_budget INTEGER, unused_alert_days INTEGER)"))
        c.execute(text("CREATE TABLE subscriptions (id INTEGER PRIMARY KEY, user_id INTEGER, name VARCHAR(50),"
                       " amount INTEGER, cycle VARCHAR(10), category VARCHAR(20), status VARCHAR(10),"
                       " shared_count INTEGER, cancel_url VARCHAR(500), last_used_at DATE, next_billing_date DATE)"))
        c.execute(text("INSERT INTO users VALUES (1, 'old@test.com', 'x', NULL, 30)"))
        c.execute(text("INSERT INTO subscriptions VALUES (1, 1, '넷플릭스', 13500, 'month', '영상', 'active', 1,"
                       " NULL, '2026-01-01', '2026-01-05')"))
    Base.metadata.create_all(eng)      # 서버 시작(lifespan)과 같은 순서
    migrate(eng)
    assert "journal_entries" in inspect(eng).get_table_names()
    with eng.connect() as c:
        assert c.execute(text("SELECT name, amount FROM subscriptions")).all() == [("넷플릭스", 13500)]
    eng.dispose()

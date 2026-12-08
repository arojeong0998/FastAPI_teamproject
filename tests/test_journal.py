"""구독 일지: 구독과 분리된 기록장. 타입별 양식·검증, 작성·수정·삭제, 탭, 소유권, 구독 삭제 후에도 유지, 예전 DB 옮기기."""
import json
import re
from datetime import date, timedelta
from urllib.parse import unquote

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, select, text

from app.journal.kinds import TYPES, kind_of, tab_order, type_for_subscription
from app.models import JournalEntry, Subscription
from app.schemas.journal import AiEntryIn, OttEntryIn, parse_entry


def sub_id(db_session, name):
    with db_session() as s:
        return s.scalar(select(Subscription.id).where(Subscription.name == name))


def entries(db_session):
    with db_session() as s:
        return list(s.scalars(select(JournalEntry).order_by(JournalEntry.id)))


def write(client, category, **fields):
    return client.post("/journal", data={"category": category, **fields}, follow_redirects=False)


@pytest.fixture
def user(login):
    return login()


@pytest.fixture
def many(user, client):
    """넷플릭스·디즈니+(영상), ChatGPT(AI) 기록을 남긴 사용자."""
    write(client, "영상", service="넷플릭스", title="오징어 게임", rating="5", watched_on="2026-12-01")
    write(client, "영상", service="디즈니+", title="무빙", rating="4", watched_on="2026-12-03")
    write(client, "AI", service="ChatGPT", title="요약", prompt="요약해 줘")
    return client


# ---------- 타입 ----------

def test_types_and_kinds():
    assert [kind_of(t) for t in ("영상", "AI", "언어 학습", "음악", "모르는 타입")] == \
        ["ott", "ai", "language", "basic", "basic"]
    order = tab_order({"음악", "헬스"})
    assert order[:3] == ["영상", "AI", "언어 학습"] and order[-2:] == ["헬스", "기타"]


@pytest.mark.parametrize("name,category,expected", [
    ("넷플릭스", "영상", "영상"), ("왓챠", "OTT", "영상"), ("ChatGPT", "기타", "AI"),
    ("스픽", "교육", "언어 학습"), ("링글", "영어 회화", "언어 학습"), ("멜론", "음악", "음악"),
    ("헬스장", "", "기타"),
])
def test_type_for_subscription(name, category, expected):
    assert type_for_subscription(name, category) == expected


# ---------- 타입별 스키마 ----------

def test_ott_schema():
    e = OttEntryIn(service=" 넷플릭스 ", title=" 무빙 ", rating="5", review="", watched_on="")
    assert e.service == "넷플릭스" and e.title == "무빙" and e.rating == 5 and e.watched_on == date.today()
    for bad in ({"title": "무빙", "rating": "6"}, {"title": "", "rating": "3"},
                {"title": "무빙", "rating": "3", "watched_on": (date.today() + timedelta(days=1)).isoformat()}):
        with pytest.raises(ValidationError):
            OttEntryIn(service="넷플릭스", **bad)
    with pytest.raises(ValidationError):
        OttEntryIn(service="", title="무빙", rating="3")          # 서비스 이름 필수


def test_ai_schema():
    e = AiEntryIn(service="ChatGPT", title=" 회의록 요약 ", prompt="요약해 줘\n- 결론 먼저", result="좋음", tags="요약")
    title, day, data = e.to_record()
    assert title == "회의록 요약" and day is None and data["prompt"].startswith("요약해 줘")
    assert set(data) == {"prompt", "result"} and not hasattr(e, "tags")      # 용도·태그 칸은 없앰 (보내도 무시)
    for bad in ({"title": "t", "prompt": "  "},
                {"title": "", "prompt": "요약"}, {"title": "가" * 61, "prompt": "요약"}):
        with pytest.raises(ValidationError):
            AiEntryIn(service="ChatGPT", **bad)


def test_language_and_basic_schema():
    assert parse_entry("language", {"service": "스픽", "expression": "break the ice", "meaning": "어색함을 깨다"}).example is None
    with pytest.raises(ValidationError):
        parse_entry("language", {"service": "스픽", "expression": "break the ice", "meaning": ""})
    assert parse_entry("basic", {"service": "멜론", "title": "메모", "memo": ""}).memo is None


# ---------- 화면: 새 기록 쓰기 → 타입 고르기 → 양식 ----------

def test_journal_needs_login(client):
    for url in ("/journal", "/journal/1/edit"):
        r = client.get(url, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login"
    assert client.get("/api/journal").status_code == 401


def dialog_of(html):
    return html[html.index('<dialog id="write-dialog"'):html.index("</dialog>")]


def open_kinds(html):
    """팝업에서 지금 보이는(disabled 아닌) 양식 종류."""
    d = dialog_of(html)
    return [k for k in ("ott", "ai", "language", "basic")
            if re.search(rf'<fieldset class="kind-fields" data-kind="{k}"\s*>', d)]


def test_write_button_opens_popup_with_type_select(user, client):
    html = client.get("/journal").text
    assert 'id="write-open"' in html and "새 기록 쓰기" in html and 'aria-haspopup="dialog"' in html
    d = dialog_of(html)
    assert 'data-open=""' in d and 'action="/journal" method="post"' not in d    # 처음엔 닫힌 팝업
    assert '<select id="write-type" name="category" data-default="영상"' in d    # 전체 탭이면 기본 타입 영상
    assert all(f'<option value="{t}"' in d for t in TYPES)
    assert d.count('class="kind-fields"') == 4 and open_kinds(html) == ["ott"]    # 4가지 양식 중 하나만 활성
    assert d.count("data-close") == 2 and "/static/journal.js" in html           # ✕ · 취소


def test_popup_default_type_is_current_tab(many, client):
    html = client.get("/journal", params={"tab": "AI"}).text
    assert 'data-default="AI"' in html and open_kinds(html) == ["ai"]
    assert '<option value="AI" data-kind="ai" data-label="프롬프트 일지" selected>' in html


@pytest.mark.parametrize("category,kind,field", [
    ("영상", "ott", 'name="rating"'), ("AI", "ai", 'name="prompt"'),
    ("언어 학습", "language", 'name="expression"'), ("음악", "basic", 'name="memo"'),
])
def test_form_changes_by_type(user, client, category, kind, field):
    html = client.get("/journal", params={"write": category}).text
    d = dialog_of(html)
    assert 'data-open="1"' in d and open_kinds(html) == [kind] and field in d and 'name="service"' in d
    assert f'<option value="{category}" data-kind="{kind}"' in d and f'list="svc-{category}"' in d


def test_service_options_from_subscriptions_and_finder(user, client, add_sub):
    add_sub(name="왓챠", category="영상", amount="7900")       # 내 구독
    html = client.get("/journal").text
    opts = html[html.index('<datalist id="svc-영상">'):]
    opts = opts[:opts.index("</datalist>")]
    assert opts.index('value="왓챠"') < opts.index('value="넷플릭스"')   # 내 구독 먼저, 그다음 구독 찾기 데이터
    assert 'value="디즈니+"' in opts and 'value="ChatGPT"' not in opts
    ai = html[html.index('<datalist id="svc-AI">'):]
    assert 'value="ChatGPT"' in ai[:ai.index("</datalist>")]


def test_service_combobox_can_reopen_full_list(user, client):
    """서비스 칸: 값을 고른 뒤에도 ▼ 로 전체 목록을 다시 열 수 있는 콤보박스 (datalist 는 데이터·JS 없을 때 대비)."""
    d = dialog_of(client.get("/journal").text)
    assert 'role="combobox"' in d and 'aria-controls="svc-listbox"' in d and 'id="svc-toggle"' in d
    assert '<ul class="combo-list" id="svc-listbox" role="listbox"' in d
    js = client.get("/static/journal.js").text
    assert "removeAttribute('list')" in js and "show('')" in js      # 기본 datalist 걸러짐 끄고, ▼ 는 항상 전체 목록
    assert "if (reset && 'svc-' + opt.value !== listId) service.value = '';" in js   # 타입을 바꾸면 서비스 칸 비우기
    assert "showType(select.value, true)" in js


def test_ai_form_has_no_tags(user, client):
    html = client.get("/journal", params={"write": "AI"}).text
    assert 'name="tags"' not in html and "용도·태그" not in html and "자주 쓴 용도" not in html
    ai = dialog_of(html)[dialog_of(html).index('<fieldset class="kind-fields" data-kind="ai"'):]
    ai = ai[:ai.index("</fieldset>")]
    assert ai.index('name="title"') < ai.index('name="prompt"') < ai.index('name="result"')


def test_old_ai_tags_are_ignored(user, client, db_session):
    """예전에 태그를 저장한 기록도 오류 없이 열리고, 카드·수정 팝업에 태그가 안 보인다."""
    write(client, "AI", service="ChatGPT", title="옛 기록", prompt="번역해 줘")
    with db_session() as s:
        e = s.scalars(select(JournalEntry)).one()
        e.data = {"prompt": "번역해 줘", "tags": ["번역", "과제"], "result": ""}
        s.commit()
        eid = e.id
    html = client.get("/journal", params={"tab": "AI"}).text
    assert "옛 기록" in html and "#번역" not in html and "자주 쓴 용도" not in html
    edit = client.get(f"/journal/{eid}/edit")
    assert edit.status_code == 200 and "번역, 과제" not in edit.text
    assert client.post(f"/journal/{eid}", data={"service": "ChatGPT", "title": "옛 기록", "prompt": "번역해 줘"}).status_code == 200


def test_popup_is_wider_on_pc(client):
    css = client.get("/static/style.css").text
    assert "@media (min-width:601px){.journal-dialog{width:min(780px,94vw)}}" in css


def test_error_keeps_popup_open_with_input(user, client):
    r = write(client, "AI", service="ChatGPT", title="", prompt="요약해 줘", result="과제용")
    d = dialog_of(r.text)
    assert r.status_code == 400 and 'data-open="1"' in d and 'role="alert"' in d and "제목" in d
    assert open_kinds(r.text) == ["ai"] and "요약해 줘</textarea>" in d and "과제용</textarea>" in d
    r = write(client, "없는 타입", service="x", title="x")
    assert r.status_code == 400 and 'data-open="1"' in dialog_of(r.text) and "구독 타입을 골라 주세요" in r.text


def test_edit_opens_prefilled_popup(many, client, db_session):
    e = next(x for x in entries(db_session) if x.category == "AI")
    html = client.get(f"/journal/{e.id}/edit").text
    d = dialog_of(html)
    assert 'data-open="1"' in d and 'data-edit="1"' in d and f'action="/journal/{e.id}"' in d
    assert '<select id="write-type" name="category" data-default="AI" disabled>' in d and open_kinds(html) == ["ai"]
    assert "수정 저장" in d and "기록 수정" in d and 'data-back="/journal?tab=AI"' in d


def test_create_edit_delete_flow(user, client, db_session):
    r = write(client, "영상", service="넷플릭스", title="오징어 게임", rating="5", review="긴장감 최고", watched_on="2026-12-01")
    assert r.status_code == 303 and unquote(r.headers["location"]) == "/journal?tab=영상"
    [e] = entries(db_session)
    assert (e.category, e.kind, e.service, e.title, e.entry_date, e.data) == (
        "영상", "ott", "넷플릭스", "오징어 게임", date(2026, 12, 1), {"rating": 5, "review": "긴장감 최고"})

    html = client.get(f"/journal/{e.id}/edit").text
    assert 'value="오징어 게임"' in html and 'value="넷플릭스"' in html and 'value="5" checked' in html and "수정 저장" in html
    client.post(f"/journal/{e.id}", data={"service": "넷플릭스", "title": "오징어 게임 3", "rating": "4", "watched_on": "2026-12-02"})
    [e] = entries(db_session)
    assert e.title == "오징어 게임 3" and e.data["rating"] == 4 and e.entry_date == date(2026, 12, 2)

    r = client.post(f"/journal/{e.id}/delete", data={"next": "/journal?tab=영상"}, follow_redirects=False)
    assert unquote(r.headers["location"]) == "/journal?tab=영상" and entries(db_session) == []


def test_invalid_entry_keeps_input(user, client, db_session):
    r = write(client, "영상", service="넷플릭스", title="무빙", rating="9", review="재밌음")
    assert r.status_code == 400 and "별점" in r.text and "재밌음" in r.text and 'name="rating"' in r.text
    r = write(client, "AI", service="ChatGPT", title="", prompt="요약해 줘")
    assert r.status_code == 400 and "제목" in r.text and "요약해 줘" in r.text
    r = write(client, "없는 타입", service="x", title="x")
    assert r.status_code == 400 and "구독 타입" in r.text
    assert entries(db_session) == []


def test_delete_next_only_internal(many, client, db_session):
    e = entries(db_session)[0]
    r = client.post(f"/journal/{e.id}/delete", data={"next": "https://evil.example"}, follow_redirects=False)
    assert r.headers["location"] == "/journal"


def test_html_is_escaped(user, client):
    write(client, "영상", service="넷플릭스", title="<script>alert(1)</script>", rating="3")
    html = client.get("/journal").text
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html


# ---------- 탭 · 서비스 뱃지 ----------

def test_tabs_and_counts(many, client):
    html = client.get("/journal").text
    tabs = ['전체 <span class="count">3</span>', '영상 <span class="count">2</span>',
            'AI <span class="count">1</span>', '언어 학습 <span class="count">0</span>', '음악 <span class="count">0</span>']
    pos = [html.index(t) for t in tabs]
    assert pos == sorted(pos) and html.count('class="svc-badge"') == 3


def test_video_tab_merges_services(many, client):
    html = client.get("/journal", params={"tab": "영상"}).text
    lst = html[html.index('class="journal-list"'):]
    assert "오징어 게임" in lst and "무빙" in lst and "요약해 줘" not in lst
    assert html.count('class="svc-badge"') == 2 and "넷플릭스" in html and "디즈니+" in html
    assert html.index("무빙") < html.index("오징어 게임")          # 최근 날짜 먼저
    assert "평균" in html


def test_empty_and_unknown_tab(many, client):
    html = client.get("/journal", params={"tab": "음악"}).text
    assert "음악 기록이 아직 없어요" in html and "write=%EC%9D%8C%EC%95%85" in html
    assert 'aria-current="page">전체' in client.get("/journal", params={"tab": "없는탭"}).text


# ---------- 구독과 분리 ----------

def test_dashboard_has_no_journal_button(user, client, add_sub):
    add_sub()
    html = client.get("/dashboard").text
    assert "📒 일지" not in html and "/subscriptions/1/journal" not in html
    nav = html[html.index("<nav>"):html.index("</nav>")]
    assert '<a href="/journal">구독 일지</a>' in nav
    assert nav.index("구독 찾기") < nav.index("구독 일지") < nav.index("구독 추가")


def test_journal_survives_subscription_delete(user, client, add_sub, db_session):
    add_sub()
    sid = sub_id(db_session, "넷플릭스")
    write(client, "영상", service="넷플릭스", title="오징어 게임", rating="5")
    client.post(f"/subscriptions/{sid}/delete")
    assert sub_id(db_session, "넷플릭스") is None
    assert [e.title for e in entries(db_session)] == ["오징어 게임"]
    assert "오징어 게임" in client.get("/journal").text


def test_old_per_subscription_urls_are_gone(user, client):
    assert client.get("/subscriptions/1/journal", follow_redirects=False).status_code in (404, 405)


# ---------- 소유권 ----------

def test_other_users_journal_is_blocked(many, client, login, db_session):
    e = entries(db_session)[0]
    client.post("/logout")
    login(email="b@test.com")
    html = client.get("/journal").text
    assert "오징어 게임" not in html[html.index('class="journal-list"'):] and '전체 <span class="count">0</span>' in html
    r = client.get(f"/journal/{e.id}/edit", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/journal"
    client.post(f"/journal/{e.id}", data={"service": "x", "title": "해킹", "rating": "1"})
    client.post(f"/journal/{e.id}/delete")
    assert [x.title for x in entries(db_session)] == ["오징어 게임", "무빙", "요약"]
    assert client.get("/api/journal").json() == []


def test_journal_api(many, client):
    body = client.get("/api/journal").json()
    assert [x["title"] for x in body] == ["요약", "무빙", "오징어 게임"]
    video = client.get("/api/journal", params={"category": "영상"}).json()
    assert {x["service"] for x in video} == {"넷플릭스", "디즈니+"} and video[0]["kind"] == "ott"


# ---------- AI 제목 · 긴 프롬프트 ----------

LONG_PROMPT = "\n".join(f"{i}. 조건을 지켜서 답해 줘" for i in range(1, 8))


def test_ai_title_and_long_prompt_folded(user, client):
    write(client, "AI", service="ChatGPT", title="긴 프롬프트", prompt=LONG_PROMPT)
    write(client, "AI", service="Claude", title="짧은 프롬프트", prompt="한 줄 요약해 줘")
    html = client.get("/journal", params={"tab": "AI"}).text
    assert "<h3>긴 프롬프트</h3>" in html and "<h3>짧은 프롬프트</h3>" in html
    assert html.count('class="prompt-more"') == 1 and "7. 조건을 지켜서 답해 줘" in html


def test_ai_entry_without_title_still_shows(user, client, db_session):
    with db_session() as s:
        s.add(JournalEntry(user_id=1, category="AI", kind="ai", service="ChatGPT", title="",
                           data={"prompt": "아주 오래된 프롬프트인데 제목이 없어요 그래서 앞부분만 보여요", "tags": []}))
        s.commit()
    html = client.get("/journal", params={"tab": "AI"}).text
    assert "<h3>아주 오래된 프롬프트인데 제목이 없어요 그래서 앞부분…</h3>" in html


def test_cards_share_same_structure(many, client):
    html = client.get("/journal").text
    assert html.count('<div class="entry-top">') == 3


# ---------- 예전 DB ----------

def make_old_db(path):
    """구독에 붙어 있던 예전 일지 테이블(journal_entries)이 있는 DB."""
    eng = create_engine(f"sqlite:///{path}")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(254), password_hash VARCHAR,"
                       " monthly_budget INTEGER, unused_alert_days INTEGER)"))
        c.execute(text("CREATE TABLE subscriptions (id INTEGER PRIMARY KEY, user_id INTEGER, name VARCHAR(50),"
                       " amount INTEGER, cycle VARCHAR(10), category VARCHAR(20), status VARCHAR(10),"
                       " shared_count INTEGER, cancel_url VARCHAR(500), last_used_at DATE, next_billing_date DATE)"))
        c.execute(text("CREATE TABLE journal_entries (id INTEGER PRIMARY KEY, subscription_id INTEGER, kind VARCHAR(10),"
                       " title VARCHAR(200), entry_date DATE, data JSON, created_at DATETIME, updated_at DATETIME)"))
        c.execute(text("INSERT INTO users VALUES (1, 'old@test.com', 'x', NULL, 30)"))
        c.execute(text("INSERT INTO subscriptions VALUES (1, 1, '넷플릭스', 13500, 'month', '영상', 'active', 1,"
                       " NULL, '2026-01-01', '2026-01-05')"))
        c.execute(text("INSERT INTO subscriptions VALUES (2, 1, 'ChatGPT', 29000, 'month', 'AI', 'active', 1,"
                       " NULL, '2026-01-01', '2026-01-05')"))
        c.execute(text("INSERT INTO journal_entries VALUES (1, 1, 'ott', '무빙', '2026-11-30', :d,"
                       " '2026-11-30 10:00:00', '2026-11-30 10:00:00')"), {"d": json.dumps({"rating": 5, "review": "최고"})})
        c.execute(text("INSERT INTO journal_entries VALUES (2, 2, 'ai', '요약해 줘', '2026-12-01', :d,"
                       " '2026-12-01 10:00:00', '2026-12-01 10:00:00')"), {"d": json.dumps({"prompt": "요약해 줘", "tags": []})})
    return eng


def test_old_db_journal_is_moved(tmp_path):
    from app.db import Base, migrate
    from app.journal.migrate import migrate_journal
    eng = make_old_db(tmp_path / "old.db")
    Base.metadata.create_all(eng)      # 서버 시작(lifespan)과 같은 순서
    migrate(eng)
    assert migrate_journal(eng) == 2
    assert migrate_journal(eng) == 0   # 다시 시작해도 중복으로 옮기지 않음
    with eng.connect() as c:
        rows = c.execute(text("SELECT user_id, category, kind, service, title, data FROM journals ORDER BY id")).all()
        assert [(r[0], r[1], r[2], r[3], r[4]) for r in rows] == [
            (1, "영상", "ott", "넷플릭스", "무빙"), (1, "AI", "ai", "ChatGPT", "요약해 줘")]
        assert json.loads(rows[0][5]) == {"rating": 5, "review": "최고"}
        assert c.execute(text("SELECT name FROM subscriptions ORDER BY id")).scalars().all() == ["넷플릭스", "ChatGPT"]
        assert "journal_entries" in inspect(eng).get_table_names()     # 예전 테이블은 지우지 않음
    eng.dispose()


def test_new_db_has_journals_table(tmp_path):
    from app.db import Base
    eng = create_engine(f"sqlite:///{tmp_path / 'new.db'}")
    Base.metadata.create_all(eng)
    cols = {c["name"] for c in inspect(eng).get_columns("journals")}
    assert {"user_id", "category", "kind", "service"} <= cols and "subscription_id" not in cols
    eng.dispose()

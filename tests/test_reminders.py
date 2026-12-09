from datetime import date, timedelta

import pytest

from app.db import migrate
from app.mail import ConsoleSender, get_mail_sender
from app.main import app
from app.models import Subscription, User
from app.reminders import build_message, due_subscriptions, send_due_reminders
from sqlalchemy import create_engine, inspect, text

TODAY = date.today()


@pytest.fixture
def outbox():
    sender = ConsoleSender()
    app.dependency_overrides[get_mail_sender] = lambda: sender
    yield sender
    app.dependency_overrides.pop(get_mail_sender, None)


def add(client, **data):
    return client.post("/subscriptions", data={"preset": "넷플릭스", "amount": "13500", **data},
                       follow_redirects=False)


def subs(db_session):
    with db_session() as s:
        return s.query(Subscription).all()


def set_cancel_on(db_session, sid, day):
    # 과거 날짜는 폼으로 넣을 수 없으니 DB에 직접 (시간이 흘러 날짜가 된 상황)
    with db_session() as s:
        s.get(Subscription, sid).cancel_on = day
        s.commit()


# ---------- 입력 검증 ----------

def test_cancel_on_saved_and_shown(login, client, db_session):
    login()
    r = add(client, cancel_on=(TODAY + timedelta(days=3)).isoformat())
    assert r.status_code == 303
    assert subs(db_session)[0].cancel_on == TODAY + timedelta(days=3)
    assert "해지 예정 D-3" in client.get("/dashboard").text


def test_cancel_on_in_past_rejected(login, client, db_session):
    login()
    r = add(client, cancel_on=(TODAY - timedelta(days=1)).isoformat())
    assert r.status_code == 400
    assert "해지 예정일은 오늘 이후 날짜로" in r.text
    assert subs(db_session) == []


def test_cancel_on_invalid_format_rejected(login, client):
    login()
    r = add(client, cancel_on="2026-02-31")
    assert r.status_code == 400 and "해지 예정일" in r.text


def test_cancel_on_optional(login, client, db_session):
    login()
    add(client)
    assert subs(db_session)[0].cancel_on is None


# ---------- 알림 발송 ----------

def test_due_reminder_sent_once(login, client, db_session):
    login()
    add(client, cancel_on=TODAY.isoformat())
    sender = ConsoleSender()
    with db_session() as s:
        assert send_due_reminders(s, sender) == 1
        assert send_due_reminders(s, sender) == 0          # 두 번째 실행: 중복 발송 없음
    mail = sender.outbox[0]
    assert mail["to"] == "a@test.com"
    assert "넷플릭스" in mail["subject"]
    assert "D-Day" in mail["text"] and "https://www.netflix.com/cancelplan" in mail["text"]
    assert subs(db_session)[0].cancel_notified_at is not None
    assert "메일 보냄" in client.get("/dashboard").text


def test_not_due_yet_and_canceled_skipped(login, client, db_session):
    login()
    add(client, cancel_on=(TODAY + timedelta(days=1)).isoformat())     # 내일
    add(client, preset="ChatGPT", amount="29000", cancel_on=TODAY.isoformat())
    chat = [x for x in subs(db_session) if x.name == "ChatGPT"][0]
    client.post(f"/subscriptions/{chat.id}/cancel")                     # 이미 해지 처리
    with db_session() as s:
        assert due_subscriptions(s, TODAY) == []
        assert send_due_reminders(s, ConsoleSender()) == 0
        # 내일이 되면 넷플릭스만 대상
        assert [x.name for x in due_subscriptions(s, TODAY + timedelta(days=1))] == ["넷플릭스"]


def test_overdue_is_still_sent(login, client, db_session):
    """서버가 꺼져 있던 사이 날짜가 지났어도 다음 검사 때 보낸다."""
    login()
    add(client, cancel_on=TODAY.isoformat())
    sid = subs(db_session)[0].id
    set_cancel_on(db_session, sid, TODAY - timedelta(days=5))
    with db_session() as s:
        assert send_due_reminders(s, ConsoleSender()) == 1


def test_changing_date_resets_flag(login, client, db_session):
    login()
    add(client, cancel_on=TODAY.isoformat())
    with db_session() as s:
        send_due_reminders(s, ConsoleSender())
    sid = subs(db_session)[0].id
    new_day = TODAY + timedelta(days=10)
    client.post(f"/subscriptions/{sid}", data={"preset": "넷플릭스", "amount": "13500",
                                               "cancel_on": new_day.isoformat()})
    sub = subs(db_session)[0]
    assert sub.cancel_on == new_day and sub.cancel_notified_at is None
    with db_session() as s:
        assert send_due_reminders(s, ConsoleSender(), today=new_day) == 1


def test_edit_keeps_past_date_without_error(login, client, db_session):
    login()
    add(client, cancel_on=TODAY.isoformat())
    sid = subs(db_session)[0].id
    set_cancel_on(db_session, sid, TODAY - timedelta(days=3))
    r = client.post(f"/subscriptions/{sid}", data={"preset": "넷플릭스", "amount": "15000",
                                                   "cancel_on": (TODAY - timedelta(days=3)).isoformat()},
                    follow_redirects=False)
    assert r.status_code == 303      # 날짜를 안 바꿨으면 과거여도 저장 가능


def test_failed_send_is_retried_later(login, client, db_session):
    class Broken:
        backend = "smtp"
        def describe(self):
            return "SMTP 모드 · 가짜"
        def send(self, *a, **k):
            raise ConnectionError("SMTP down")
    login()
    add(client, cancel_on=TODAY.isoformat())
    with db_session() as s:
        assert send_due_reminders(s, Broken()) == 0
    assert subs(db_session)[0].cancel_notified_at is None     # 보낸 것으로 표시하지 않음
    with db_session() as s:
        assert send_due_reminders(s, ConsoleSender()) == 1


def test_message_without_cancel_url():
    sub = Subscription(name="왓챠", amount=7900, cycle="month", shared_count=1,
                       cancel_on=TODAY, started_at=None, cancel_url=None)
    subject, text_body, html = build_message(sub, User(email="x@test.com"))
    assert subject == "[구독 매니저] 왓챠를 해지하세요."
    # 해지 URL 이 없으면 검색 링크로 대신 안내
    assert "해지 방법 찾아보기" in html and "google.com/search" in html and "google.com/search" in text_body


# ---------- 수동 실행 버튼 ----------

def test_test_mail_button_console_mode_is_explicit(login, client, outbox):
    login()
    r = client.post("/reminders/test")
    assert r.status_code == 200
    assert "현재 콘솔 모드: 실제 메일은 발송되지 않아요" in r.text
    assert "MAIL_BACKEND=smtp" in r.text
    assert "잘 되어 있어요" not in r.text and "메일을 보냈어요" not in r.text
    assert outbox.outbox[0]["to"] == "a@test.com"
    assert "잘 되어 있어요" not in outbox.outbox[0]["text"]


def test_dashboard_panel_hides_console_warning(login, client, outbox):
    login()
    page = client.get("/dashboard").text
    assert "현재 콘솔 모드" not in page   # 빨간 안내 박스는 숨김
    assert "● 콘솔 모드" in page          # 상태 배지는 그대로


def test_reminder_panel_hidden_on_render(login, client, outbox, monkeypatch):
    monkeypatch.delenv("SHOW_REMINDER_PANEL", raising=False)
    monkeypatch.setenv("RENDER", "true")          # Render가 배포 환경에 자동으로 넣는 값
    login()
    page = client.get("/dashboard").text
    assert "해지 알림 메일" not in page and "테스트 메일" not in page and "지금 확인" not in page


def test_reminder_panel_shown_locally(login, client, outbox, monkeypatch):
    monkeypatch.delenv("SHOW_REMINDER_PANEL", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    login()
    page = client.get("/dashboard").text
    assert "해지 알림 메일" in page and "테스트 메일" in page and "지금 확인" in page


@pytest.mark.parametrize("flag,render,shown", [
    ("on", "true", True), ("off", "", False), ("true", "true", True), ("0", "", False)])
def test_reminder_panel_env_override(login, client, outbox, monkeypatch, flag, render, shown):
    monkeypatch.setenv("SHOW_REMINDER_PANEL", flag)
    monkeypatch.setenv("RENDER", render)
    login()
    assert ("해지 알림 메일" in client.get("/dashboard").text) is shown


class FakeSmtp:
    """SMTP 모드처럼 보이는 가짜 발송기."""
    backend = "smtp"
    def __init__(self, error=None):
        self.error, self.sent = error, []
    def describe(self):
        return "SMTP 모드 · smtp.gmail.com:587 · me@gmail.com"
    def send(self, to, subject, text, html=None):
        if self.error:
            raise self.error
        self.sent.append(to)


@pytest.fixture
def use_sender():
    def _use(sender):
        app.dependency_overrides[get_mail_sender] = lambda: sender
        return sender
    yield _use
    app.dependency_overrides.pop(get_mail_sender, None)


def test_smtp_success_message(login, client, use_sender):
    sender = use_sender(FakeSmtp())
    login()
    r = client.post("/reminders/test")
    assert "a@test.com로 메일을 보냈어요" in r.text and "스팸함" in r.text
    assert sender.sent == ["a@test.com"]
    page = client.get("/dashboard").text
    assert "● 발송 켜짐" in page and "현재 콘솔 모드" not in page


def test_smtp_auth_failure_is_readable_and_hides_password(login, client, use_sender):
    import smtplib
    use_sender(FakeSmtp(smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")))
    login()
    r = client.post("/reminders/test")
    assert "메일 계정 로그인 실패" in r.text and "앱 비밀번호" in r.text
    assert "secret12" not in r.text


def test_smtp_connection_failure_message(login, client, use_sender):
    import socket
    use_sender(FakeSmtp(socket.gaierror("Name or service not known")))
    login()
    assert "메일 서버에 연결하지 못했어요" in client.post("/reminders/test").text


def test_run_now_reports_failure(login, client, use_sender):
    import smtplib
    use_sender(FakeSmtp(smtplib.SMTPAuthenticationError(535, b"bad")))
    login()
    add(client, cancel_on=TODAY.isoformat())
    r = client.post("/reminders/run")
    assert "1건 실패" in r.text and "메일 계정 로그인 실패" in r.text


def test_run_now_only_my_subscriptions(login, client, db_session, outbox):
    login("other@test.com")
    add(client, cancel_on=TODAY.isoformat())
    client.post("/logout")
    login("me@test.com")
    add(client, preset="ChatGPT", amount="29000", cancel_on=TODAY.isoformat())
    r = client.post("/reminders/run")
    assert "1건을 보냈어요" in r.text and "현재 콘솔 모드" in r.text
    assert [m["to"] for m in outbox.outbox] == ["me@test.com"]   # 남의 구독 메일은 안 보냄


def test_reminder_buttons_require_login(client, outbox):
    assert client.post("/reminders/test", follow_redirects=False).headers["location"] == "/login"
    assert client.post("/reminders/run", follow_redirects=False).headers["location"] == "/login"
    assert outbox.outbox == []


# ---------- 기존 DB 호환 ----------

def test_migrate_adds_cancel_columns(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path}/old.db")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE subscriptions (id INTEGER PRIMARY KEY, started_at DATE)"))
        c.execute(text("INSERT INTO subscriptions VALUES (1, '2026-01-01')"))
    migrate(eng)
    cols = {col["name"] for col in inspect(eng).get_columns("subscriptions")}
    assert {"cancel_on", "cancel_notified_at"} <= cols
    with eng.connect() as c:
        assert c.execute(text("SELECT started_at FROM subscriptions")).scalar() == "2026-01-01"


# ---------- SMTP 백엔드 (실제 서버 없이 smtplib 을 가짜로 바꿔서 확인) ----------

def test_smtp_sender_uses_starttls_and_login(monkeypatch):
    import app.mail as mail
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            calls.append(("connect", host, port))
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context=None): calls.append(("starttls",))
        def login(self, u, p): calls.append(("login", u, p))
        def send_message(self, msg): calls.append(("send", msg["To"], msg["Subject"]))

    monkeypatch.setattr(mail.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setenv("MAIL_BACKEND", "smtp")
    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "me@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-password")
    sender = mail.build_sender()
    assert sender.backend == "smtp" and sender.mail_from == "me@gmail.com"
    sender.send("to@test.com", "제목", "본문", "<p>본문</p>")
    assert calls == [("connect", "smtp.gmail.com", 587), ("starttls",),
                     ("login", "me@gmail.com", "app-password"), ("send", "to@test.com", "제목")]


def test_smtp_without_host_falls_back_to_console(monkeypatch):
    import app.mail as mail
    monkeypatch.setenv("MAIL_BACKEND", "smtp")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    assert mail.build_sender().backend == "console"



@pytest.mark.parametrize("env,expected", [
    ({"MAIL_BACKEND": "console"}, ("console", None)),
    ({"MAIL_BACKEND": "smtp", "SMTP_USER": "me@gmail.com", "SMTP_PASSWORD": "abcd efgh ijkl mnop"},
     ("smtp", "smtp.gmail.com:587")),                                    # 호스트 비어도 Gmail 추측
    ({"MAIL_BACKEND": "smtp", "SMTP_USER": "me@school.ac.kr", "SMTP_PASSWORD": "x"},
     ("console", "SMTP_HOST가 비어 있어요")),
    ({"MAIL_BACKEND": "smtp", "SMTP_HOST": "smtp.gmail.com", "SMTP_USER": "me@gmail.com",
      "SMTP_PASSWORD": ""}, ("console", "SMTP_PASSWORD가 비어 있어요")),   # .env에 빈 줄이 덮어쓴 경우
])
def test_build_sender_config(monkeypatch, env, expected):
    import app.mail as mail
    for k in ("MAIL_BACKEND", "SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "MAIL_FROM"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    sender = mail.build_sender()
    backend, hint = expected
    assert sender.backend == backend
    if hint:
        assert hint in sender.describe()
    if backend == "smtp":
        assert sender.password == "abcdefghijklmnop"        # 앱 비밀번호 띄어쓰기 제거
        assert "abcd" not in repr(sender) and "abcd" not in sender.describe()   # 비밀번호 노출 없음


def test_startup_log_has_ascii_marker_and_no_secret(monkeypatch, caplog):
    """cmd 의 findstr MAIL_BACKEND 로 찾을 수 있고, 비밀번호 값은 찍히지 않아야 한다."""
    import logging
    from app import mail
    for k, v in {"MAIL_BACKEND": "smtp", "SMTP_USER": "a@gmail.com", "SMTP_PASSWORD": "",
                 "SMTP_HOST": "", "SMTP_PORT": "", "MAIL_FROM": ""}.items():
        monkeypatch.setenv(k, v)
    mail.set_mail_sender(None)
    with caplog.at_level(logging.WARNING, logger="mail"):
        mail.log_mail_config()
    assert "MAIL_BACKEND=console reason=SMTP_PASSWORD_EMPTY" in caplog.text
    assert "SMTP_PASSWORD=empty" in caplog.text

    caplog.clear()
    monkeypatch.setenv("SMTP_PASSWORD", "abcd efgh ijkl mnop")
    mail.set_mail_sender(None)
    with caplog.at_level(logging.WARNING, logger="mail"):
        mail.log_mail_config()
    assert "MAIL_BACKEND=smtp host=smtp.gmail.com:587" in caplog.text
    assert "SMTP_PASSWORD=set" in caplog.text
    assert "abcd" not in caplog.text and "efgh" not in caplog.text
    mail.set_mail_sender(None)


# ---------- 메일 디자인 (HTML + 텍스트 대체본) ----------

def _sub(**kw):
    base = dict(name="넷플릭스", amount=13500, cycle="month", shared_count=1, started_at=TODAY.replace(day=1),
                cancel_on=TODAY, cancel_url="https://www.netflix.com/cancelplan")
    return Subscription(**{**base, **kw})


def test_reminder_email_follows_spec():
    subject, text_body, html = build_message(_sub(cancel_on=TODAY + timedelta(days=5)), User(email="x@test.com"), TODAY)
    c = TODAY + timedelta(days=5)
    assert subject == "[구독 매니저] 넷플릭스를 해지하세요."
    line = f"해지 설정일: {c.year}년 {c.month}월 {c.day}일, D-5"
    f1 = "구독 매니저에서 넷플릭스의 해지일이 도래하여 보낸 메일입니다."
    f2 = "알림을 그만 받으려면 대시보드에서 해지 예정일을 지워 주세요."
    for part in ("넷플릭스 해지 기간이 도래해요.", "해지 설정일", f"{c.year}년 {c.month}월 {c.day}일", "D-5",
                 "해지하러 가기", "https://www.netflix.com/cancelplan", f1 + "<br>" + f2, "#2AC1BC", "cid:logo"):
        assert part in html, part
    footer = f1 + "\n" + f2      # 텍스트 버전도 2줄
    assert "연결 완료" not in html and "<td style=\"padding:10px 16px" not in html   # 배지·표 없음
    for part in ("넷플릭스 해지 기간이 도래해요.", line, "https://www.netflix.com/cancelplan", footer):
        assert part in text_body
    assert "<" not in text_body


def test_dday_labels():
    from app.emails import dday
    assert dday(TODAY, TODAY) == "D-Day"
    assert dday(TODAY + timedelta(days=3), TODAY) == "D-3"
    assert dday(TODAY - timedelta(days=2), TODAY) == "D+2"


def test_object_particle():
    from app.emails import obj
    assert obj("넷플릭스") == "넷플릭스를" and obj("멜론") == "멜론을" and obj("쿠팡 와우") == "쿠팡 와우를"
    assert obj("Netflix") == "Netflix를" and obj("Melon") == "Melon을" and obj("ChatGPT") == "ChatGPT를"
    assert obj("디즈니+") == "디즈니+를" and obj("Spotify") == "Spotify를"


def test_reminder_html_escapes_user_values():
    evil = '<script>alert(1)</script>"&'
    subject, _, html = build_message(_sub(name=evil, cancel_url='https://x.com/?a=1&b="><img src=x>'),
                                     User(email="x@test.com"), TODAY)
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert '"><img src=x>' not in html


def test_reminder_past_due_shows_d_plus():
    _, _, html = build_message(_sub(cancel_on=TODAY - timedelta(days=2)), User(email="x@test.com"), TODAY)
    assert "D+2" in html


def test_email_is_multipart_with_from_name_and_logo():
    from app.mail import build_email
    subject, text_body, html = build_message(_sub(), User(email="x@test.com"), TODAY)
    msg = build_email("me@gmail.com", "x@test.com", subject, text_body, html)
    assert msg["From"].addresses[0].display_name == "구독 매니저"
    assert msg["From"].addresses[0].addr_spec == "me@gmail.com"
    assert msg.get_content_type() == "multipart/alternative"
    plain = msg.get_body(preferencelist=("plain",))
    assert "넷플릭스" in plain.get_content()
    html_part = msg.get_body(preferencelist=("html",))
    assert "해지하러 가기" in html_part.get_content()
    images = [p for p in msg.walk() if p.get_content_type() == "image/png"]
    assert images and images[0]["Content-ID"] == "<logo>"


def test_mail_from_with_own_name_is_kept():
    from app.mail import from_header
    assert from_header('"내 이름" <me@gmail.com>').display_name == "내 이름"
    assert from_header("me@gmail.com").display_name == "구독 매니저"


def test_test_mail_has_html(login, client, outbox):
    login()
    client.post("/reminders/test")
    m = outbox.outbox[0]
    # 실제 해지 알림과 같은 양식 + 예시 구독 Netflix
    assert m["subject"] == "[구독 매니저] Netflix를 해지하세요."
    assert "Netflix 해지 기간이 도래해요." in m["html"] and "D-Day" in m["html"]
    assert "netflix.com" in m["html"] and "Netflix의 해지일이 도래하여" in m["text"]


def test_preview_pages(login, client):
    assert client.get("/reminders/preview", follow_redirects=False).status_code in (302, 303)
    login()
    r = client.get("/reminders/preview")
    assert r.status_code == 200 and "해지 예정일" in r.text and "/static/logo.png" in r.text
    r = client.get("/reminders/preview?kind=test")
    assert "Netflix 해지 기간이 도래해요." in r.text


def test_dashboard_mail_panel_layout(login, client, outbox):
    login()
    page = client.get("/dashboard").text
    assert 'class="mail-to" title="a@test.com"' in page
    assert "● 콘솔 모드" in page and "자세히" not in page and "📧" not in page

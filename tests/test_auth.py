from app.models import User


def test_index_shows_landing(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "내 구독" in r.text


def test_landing_has_opening_video(client):
    html = client.get("/").text
    assert 'id="intro"' in html and 'role="dialog"' in html and "건너뛰기" not in html
    assert 'src="/static/hero.mp4"' in html and 'poster="/static/hero-poster.jpg"' in html
    assert "muted" in html and "playsinline" in html and "prefers-reduced-motion" in html
    assert "sessionStorage" not in html            # 첫 화면에 올 때마다 다시 재생
    assert '"Escape"' in html and 'addEventListener("click"' in html and "v.pause()" in html   # 클릭·Esc로 닫기
    assert 'class="logo" href="/"' in html           # 로고 = 홈 버튼
    assert "무료로 시작하기" in html
    assert client.get("/static/hero.mp4").status_code == 200


def test_landing_without_video_file(client, monkeypatch):
    from pathlib import Path
    from app.routers import pages
    monkeypatch.setattr(pages, "HERO_VIDEO", Path("app/static/없는파일.mp4"))
    html = client.get("/").text
    assert "hero.mp4" not in html and 'id="intro"' not in html and "무료로 시작하기" in html


def test_landing_has_logo_marquee(client):
    from app.presets import PRESETS
    html = client.get("/").text
    assert 'class="marquee"' in html and "marquee-track" in html
    assert html.count('class="marquee-list"') == 2 and 'aria-hidden="true"' in html   # 두 번째 줄은 숨김
    for name in PRESETS:                       # 모든 카테고리의 서비스가 들어감
        assert html.count(f'<span class="logo-name">{name}</span>') == 2


def test_logo_items_use_file_when_present(tmp_path):
    from app.presets import PRESETS, logo_items
    (tmp_path / "netflix.png").write_bytes(b"x")
    items = {it["name"]: it for it in logo_items(tmp_path)}
    assert len(items) == len(PRESETS)
    assert items["넷플릭스"]["src"] == "/static/logos/netflix.png"
    assert items["멜론"]["src"] is None and items["멜론"]["initial"] == "멜"   # 없으면 첫 글자 동그라미


def test_signup_then_dashboard(login, client):
    login()
    r = client.get("/dashboard")
    assert r.status_code == 200
    assert "이번 달 내 부담 지출" in r.text


def test_duplicate_signup_is_rejected(login, client):
    login()
    r = client.post("/signup", data={"email": "a@test.com", "password": "secret12"})
    assert r.status_code == 400
    assert "이미 가입된 이메일" in r.text


def test_email_is_case_insensitive(login, client, db_session):
    login(email="Mixed@Test.com")
    with db_session() as s:
        assert s.query(User).one().email == "mixed@test.com"
    client.post("/logout")
    r = client.post("/login", data={"email": "MIXED@test.com", "password": "secret12"},
                    follow_redirects=False)
    assert r.status_code == 303


def test_wrong_password(login, client):
    login()
    client.post("/logout")
    r = client.post("/login", data={"email": "a@test.com", "password": "wrong!!"})
    assert r.status_code == 400
    assert "맞지 않아요" in r.text


def test_signup_validation(client):
    r = client.post("/signup", data={"email": "not-an-email", "password": "longenough"})
    assert r.status_code == 400


def test_signup_password_needs_8_chars(client, db_session):
    r = client.post("/signup", data={"email": "short@test.com", "password": "1234567"})
    assert r.status_code == 400
    assert "비밀번호는 8자 이상으로 입력해 주세요." in r.text
    with db_session() as s:
        assert s.query(User).count() == 0


def test_signup_page_shows_password_hint_and_no_demo(client):
    signup = client.get("/signup").text
    assert "8자 이상" in signup
    assert 'minlength="8"' in signup
    for path in ("/", "/signup", "/login"):
        assert "데모로 체험하기" not in client.get(path).text


def test_old_short_password_can_still_login(client, db_session):
    # 8자 규칙 이전에 가입한 계정도 로그인은 되어야 한다
    from app.security import hash_pw
    with db_session() as s:
        s.add(User(email="old@test.com", password_hash=hash_pw("abc123")))
        s.commit()
    r = client.post("/login", data={"email": "old@test.com", "password": "abc123"},
                    follow_redirects=False)
    assert r.status_code == 303


def test_password_is_hashed(login, db_session):
    login()
    with db_session() as s:
        user = s.query(User).one()
    assert "secret12" not in user.password_hash
    assert "$" in user.password_hash


def test_logout_requires_post(login, client):
    login()
    assert client.get("/logout").status_code == 405
    client.post("/logout")
    assert client.get("/dashboard", follow_redirects=False).headers["location"] == "/login"


def test_dashboard_requires_login(client):
    r = client.get("/dashboard", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"

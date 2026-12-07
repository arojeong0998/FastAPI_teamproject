import pytest

from app.models import Subscription


def get_subs(db_session):
    with db_session() as s:
        return s.query(Subscription).all()


def test_create_subscription(login, add_sub, client, db_session):
    login()
    assert add_sub().status_code == 303
    subs = get_subs(db_session)
    assert len(subs) == 1 and subs[0].amount == 17000
    assert "넷플릭스" in client.get("/dashboard").text


@pytest.mark.parametrize("field,value", [
    ("amount", "-5000"),            # 음수 금액
    ("amount", "abc"),              # 숫자가 아님
    ("cycle", "weekly"),            # 없는 결제 주기
    ("shared_count", "0"),          # 0명
    ("started_at", "2026-13-40"),   # 없는 날짜 (예전엔 500 에러)
    ("started_at", "1990-01-01"),   # 너무 옛날
    ("name", "   "),
])
def test_invalid_input_is_rejected(login, add_sub, db_session, field, value):
    login()
    r = add_sub(**{field: value})
    assert r.status_code == 400
    assert "다시 확인해 주세요" in r.text
    assert get_subs(db_session) == []


def test_form_keeps_values_after_error(login, add_sub):
    login()
    r = add_sub(name="유튜브", amount="-1")
    assert 'value="유튜브"' in r.text


def test_monthly_share_with_sharing_and_yearly(login, add_sub, client):
    login()
    add_sub(name="넷플릭스", amount="17000", shared_count="4")   # 4250
    add_sub(name="쿠팡", amount="60000", cycle="year")           # 5000
    assert "₩9,250" in client.get("/dashboard").text


def test_price_history_on_update(login, add_sub, client, db_session):
    login()
    add_sub(amount="13500")
    sid = get_subs(db_session)[0].id
    client.post(f"/subscriptions/{sid}", data={"name": "넷플릭스", "amount": "17000"})
    with db_session() as s:
        sub = s.get(Subscription, sid)
        assert [h.amount for h in sub.history] == [13500, 17000]
        assert sub.price_change == 3500
    assert "3,500" in client.get("/dashboard").text


def test_cancel_restore_delete(login, add_sub, client, db_session):
    login()
    add_sub()
    sid = get_subs(db_session)[0].id
    client.post(f"/subscriptions/{sid}/cancel")
    assert get_subs(db_session)[0].status == "canceled"
    assert "해지한 구독" in client.get("/dashboard").text
    client.post(f"/subscriptions/{sid}/restore")
    assert get_subs(db_session)[0].status == "active"
    client.post(f"/subscriptions/{sid}/delete")
    assert get_subs(db_session) == []


def test_unknown_action_is_422(login, add_sub, client, db_session):
    login()
    add_sub()
    sid = get_subs(db_session)[0].id
    assert client.post(f"/subscriptions/{sid}/hack").status_code == 422
    assert client.post(f"/subscriptions/{sid}/use").status_code == 422   # 삭제된 '사용했어요' 기능


def test_cannot_touch_other_users_subscription(login, add_sub, client, db_session):
    login("owner@test.com")
    add_sub()
    sid = get_subs(db_session)[0].id
    client.post("/logout")
    login("attacker@test.com")
    client.post(f"/subscriptions/{sid}", data={"name": "hacked", "amount": "1"})
    client.post(f"/subscriptions/{sid}/delete")
    subs = get_subs(db_session)
    assert len(subs) == 1 and subs[0].name == "넷플릭스"
    assert client.get(f"/subscriptions/{sid}/edit", follow_redirects=False).status_code == 303


def test_budget_over_and_invalid(login, add_sub, client):
    login()
    add_sub(amount="30000")
    client.post("/budget", data={"monthly_budget": "20000"})
    assert "넘었어요" in client.get("/dashboard").text
    r = client.post("/budget", data={"monthly_budget": "abc"})   # 예전엔 500 에러
    assert r.status_code == 200
    assert "0 이상의 숫자" in r.text
    client.post("/budget", data={"monthly_budget": "-1"})
    assert "넘었어요" in client.get("/dashboard").text   # 잘못된 값은 저장되지 않음


def test_demo_is_post_and_resettable(client):
    assert client.get("/demo").status_code == 405
    for _ in range(2):   # 여러 번 눌러도 같은 상태로 초기화
        r = client.post("/demo", follow_redirects=False)
        assert r.status_code == 303
    text = client.get("/dashboard").text
    assert text.count("<article class=\"card sub\">") == 5
    assert "티빙" in text and "해지하러 가기" in text


def test_empty_dashboard_has_big_add_button(login, client):
    login()
    text = client.get("/dashboard").text
    assert "아직 등록한 구독이 없어요" in text
    assert "첫 구독 추가하기" in text
    assert "/subscriptions/new?preset=" in text


def test_preset_prefills_form(login, client):
    login()
    text = client.get("/subscriptions/new", params={"preset": "넷플릭스"}).text
    assert 'value="넷플릭스"' in text and "selected" in text
    assert 'value="13500"' in text and 'value="영상"' in text
    # 목록에 없는 값은 무시
    assert 'value="hack"' not in client.get("/subscriptions/new", params={"preset": "hack"}).text


def test_preset_submit_uses_service_name_and_defaults(login, client, db_session):
    login()
    r = client.post("/subscriptions", data={"preset": "넷플릭스", "name": "", "amount": "17000",
                                            "cycle": "month", "category": "", "cancel_url": ""},
                    follow_redirects=False)
    assert r.status_code == 303
    sub = get_subs(db_session)[0]
    assert sub.name == "넷플릭스" and sub.amount == 17000      # 금액은 사용자가 고친 값
    assert sub.category == "영상"
    assert sub.cancel_url == "https://www.netflix.com/cancelplan"


def test_custom_service_needs_name(login, client):
    login()
    r = client.post("/subscriptions", data={"preset": "", "name": "", "amount": "1000"})
    assert r.status_code == 400


def test_next_billing_from_started_at(login, add_sub, client, db_session):
    from datetime import date
    from app.billing import add_months
    login()
    today = date.today()
    start = add_months(today.replace(day=min(today.day, 28)), -3)   # 말일 보정에 안 걸리게
    add_sub(started_at=start.isoformat())
    sub = get_subs(db_session)[0]
    assert sub.started_at == start
    expected = today.replace(day=min(today.day, 28))
    if expected < today:
        expected = add_months(expected, 1)
    assert sub.next_billing_date == expected   # 보통은 3개월 전 오늘 가입 → 오늘 결제
    if expected == today:
        assert "오늘 결제" in client.get("/dashboard").text


def test_cancel_url_comes_from_preset_not_form(login, client, db_session):
    login()
    # 폼에 주소를 끼워 넣어도 무시되고, 서비스 목록의 주소가 저장된다
    client.post("/subscriptions", data={"preset": "넷플릭스", "amount": "13500",
                                        "cancel_url": "javascript:alert(1)"})
    client.post("/subscriptions", data={"preset": "", "name": "왓챠", "amount": "7900"})
    subs = {s.name: s for s in get_subs(db_session)}
    assert subs["넷플릭스"].cancel_url == "https://www.netflix.com/cancelplan"
    assert subs["왓챠"].cancel_url is None
    text = client.get("/dashboard").text
    assert 'href="https://www.netflix.com/cancelplan"' in text
    assert "해지 방법 찾기" in text          # 주소가 없는 서비스는 검색으로 연결
    assert 'name="cancel_url"' not in client.get("/subscriptions/new").text


def test_edit_keeps_stored_cancel_url(login, client, db_session):
    login()
    client.post("/subscriptions", data={"preset": "", "name": "옛날서비스", "amount": "1000"})
    sid = get_subs(db_session)[0].id
    with db_session() as s:
        s.get(Subscription, sid).cancel_url = "https://example.com/cancel"
        s.commit()
    client.post(f"/subscriptions/{sid}", data={"preset": "", "name": "옛날서비스", "amount": "2000"})
    assert get_subs(db_session)[0].cancel_url == "https://example.com/cancel"


def test_schema_rejects_non_http_cancel_url():
    import pytest as _pytest
    from pydantic import ValidationError
    from app.schemas.subscription import SubscriptionIn
    with _pytest.raises(ValidationError):
        SubscriptionIn(name="x", amount=1, cancel_url="javascript:alert(1)")

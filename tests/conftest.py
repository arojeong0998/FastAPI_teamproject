import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app


@pytest.fixture
def db_session():
    # 테스트마다 새 인메모리 SQLite DB를 쓴다 (실제 dev.db / Postgres는 건드리지 않음)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(engine, expire_on_commit=False)

    def override_get_db():
        with TestingSession() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db
    yield TestingSession
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def client(db_session):
    return TestClient(app)


@pytest.fixture
def login(client):
    def _login(email="a@test.com", password="secret12"):
        r = client.post("/signup", data={"email": email, "password": password},
                        follow_redirects=False)
        assert r.status_code == 303
        return client
    return _login


@pytest.fixture
def add_sub(client):
    def _add(**overrides):
        data = {"name": "넷플릭스", "amount": "17000", "cycle": "month",
                "category": "영상", "shared_count": "1"}
        data.update(overrides)
        return client.post("/subscriptions", data=data, follow_redirects=False)
    return _add

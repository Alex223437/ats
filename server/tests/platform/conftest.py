from __future__ import annotations

import importlib
import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# database.py creates the PostgreSQL engine and the routes load these on import; the light
# CI jobs do without them, the job with the packages of the Docker image has them all.
PLATFORM_PACKAGES = ("psycopg2", "fastapi", "jose", "passlib", "email_validator", "cryptography")


def need(package):
    """Skip without the package; in the CI job that has them all, a missing one is an error."""
    if os.getenv("REQUIRE_TENSORFLOW"):
        importlib.import_module(package)
    else:
        pytest.importorskip(package)


SECRET_KEY = "a secret key that only the tests use, 48 characters"


@pytest.fixture
def make_session(tmp_path, monkeypatch):
    """Sessions on one SQLite file with the tables of the platform."""
    for package in PLATFORM_PACKAGES:
        need(package)
    import models  # noqa: F401  registers every table
    import settings
    from database import Base

    monkeypatch.setattr(settings, "SECRET_KEY", SECRET_KEY)
    engine = create_engine(f"sqlite:///{tmp_path / 'platform.db'}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


@pytest.fixture
def db(make_session):
    with make_session() as session:
        yield session


@pytest.fixture
def browser(make_session):
    """The running application: each ``browser()`` is a client with cookies of its own."""
    need("httpx2")  # FastAPI's test client
    from fastapi.testclient import TestClient

    from database import get_db
    from main import app

    def session():
        with make_session() as db:
            yield db

    app.dependency_overrides[get_db] = session
    # https: the session cookie is only sent over an encrypted connection.
    yield lambda: TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
    app.dependency_overrides.clear()


@pytest.fixture
def password():
    return "correct horse 1"


@pytest.fixture
def sign_up(browser, password):
    """A new account and the browser it is logged in with."""

    def _sign_up(username="ann", email=None):
        client = browser()
        email = email or f"{username}@example.com"
        account = {"username": username, "email": email, "password": password}
        answer = client.post("/register", json=account)
        assert answer.status_code == 200, answer.text
        login = client.post("/token", data={"username": email, "password": password})
        assert login.status_code == 200, login.text
        return client

    return _sign_up


@pytest.fixture
def alpaca(monkeypatch):
    """Alpaca's trading API in memory; every user of the platform would share this account."""
    need("cryptography")
    from fake_alpaca import FakeAlpaca
    from services import alpaca as client

    fake = FakeAlpaca()
    monkeypatch.setattr(client.requests, "Session", lambda: fake)
    return fake

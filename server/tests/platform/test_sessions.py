"""Logging in, and sessions that go on when the account changes."""

from __future__ import annotations

import pytest

NEW_PASSWORD = "battery staple 2"


def change(client, **fields):
    return client.put("/user/settings/profile", json=fields)


def test_a_new_email_does_not_log_the_user_out(sign_up):
    client = sign_up("ann")
    answer = change(client, username="anna", email="new@example.com")
    assert answer.status_code == 200
    assert answer.json()["username"] == "anna"

    me = client.get("/users/me")
    assert me.status_code == 200
    assert me.json()["email"] == "new@example.com"


def test_an_old_session_never_opens_the_account_of_the_next_owner_of_an_email(sign_up, browser):
    ann = sign_up("ann")
    old = dict(ann.cookies)
    change(ann, email="new@example.com")
    sign_up("bob", "ann@example.com")

    stale = browser()
    stale.cookies.update(old)
    assert stale.get("/users/me").json()["username"] == "ann"


def test_a_new_password_ends_the_other_sessions_only(sign_up, browser, password):
    client = sign_up("ann")
    other = browser()
    other.cookies.update(dict(client.cookies))
    assert other.get("/users/me").status_code == 200

    assert change(client, password=NEW_PASSWORD).status_code == 200
    assert client.get("/users/me").status_code == 200
    assert other.get("/users/me").status_code == 401
    assert other.get("/refresh").status_code == 401

    old_login = {"username": "ann@example.com", "password": password}
    assert browser().post("/token", data=old_login).status_code == 401


def test_the_cookie_lives_as_long_as_the_session_inside(sign_up):
    from settings import ACCESS_TOKEN_EXPIRE_MINUTES

    cookie = sign_up("ann").get("/refresh").headers["set-cookie"]
    assert f"Max-Age={ACCESS_TOKEN_EXPIRE_MINUTES * 60}" in cookie
    assert "HttpOnly" in cookie and "Secure" in cookie


def test_an_expired_or_forged_token_is_no_session(sign_up, browser, monkeypatch):
    from services import security

    monkeypatch.setattr(security, "ACCESS_TOKEN_EXPIRE_MINUTES", -1)
    assert sign_up("ann").get("/users/me").status_code == 401
    client = browser()
    client.cookies.set("access_token", "not.a.token")
    assert client.get("/users/me").status_code == 401


@pytest.mark.parametrize(
    "login", ["Ann@Example.com", "ann@example.com", " ann@example.com ", "ann"]
)
def test_people_log_in_with_the_email_in_any_case_or_the_username(
    sign_up, browser, password, login
):
    sign_up("ann", "Ann@example.com")
    data = {"username": login, "password": password}
    assert browser().post("/token", data=data).status_code == 200


def test_a_username_that_equals_an_email_cannot_block_its_owner(db, sign_up, browser, password):
    from models import User

    db.add(User(username="ann@example.com", email="mallory@example.com", password="x"))
    db.commit()
    assert sign_up("ann").get("/users/me").json()["username"] == "ann"

    account = {"username": "bob@example.com", "email": "m2@example.com", "password": password}
    answer = browser().post("/register", json=account)
    assert answer.status_code == 422
    assert "cannot contain @" in answer.text


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"username": "   "}, "Choose a username"),
        ({"username": "x" * 41}, "at most 40 characters"),
        ({"password": "a1" * 40}, "Password is too long"),
        ({"password": "short1"}, "at least 8 characters"),
        ({"password": "only letters"}, "must contain digits"),
    ],
)
def test_what_an_account_cannot_have_is_refused_with_the_reason(browser, password, change, message):
    account = {"username": "ann", "email": "ann@example.com", "password": password, **change}
    answer = browser().post("/register", json=account)
    assert answer.status_code == 422
    assert message in answer.text


def test_a_login_with_an_endless_password_is_just_a_wrong_one(sign_up, browser):
    sign_up("ann")
    data = {"username": "ann", "password": "a1" * 500}
    assert browser().post("/token", data=data).status_code == 401


def test_an_email_in_another_case_belongs_to_the_same_account(sign_up, browser, password):
    ann = sign_up("ann")
    account = {"username": "bob", "email": "ANN@example.com", "password": password}
    answer = browser().post("/register", json=account)
    assert (answer.status_code, answer.json()["detail"]) == (
        400,
        "A user with this email already exists",
    )
    assert change(ann, email="Ann@example.com").status_code == 200  # her own

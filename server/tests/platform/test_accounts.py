"""New accounts, changes of an account and the preferences both start with."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import event

PASSWORD = "correct horse 1"


def register(db, username="tester", email="tester@example.com"):
    from models import User
    from routes.auth import register_user
    from schemas.user import UserCreate

    answer = register_user(UserCreate(username=username, email=email, password=PASSWORD), db)
    return db.get(User, answer["user_id"])


def test_a_new_account_starts_without_strategies(db):
    from models import Strategy

    user = register(db)
    assert db.query(Strategy).filter_by(user_id=user.id).count() == 0


@pytest.mark.parametrize(
    ("username", "email", "message"),
    [
        ("tester", "other@example.com", "username is taken"),
        ("other", "tester@example.com", "email already exists"),
    ],
)
def test_a_taken_name_or_email_is_refused_with_the_reason(db, username, email, message):
    from fastapi import HTTPException

    register(db)
    with pytest.raises(HTTPException, match=message) as error:
        register(db, username, email)
    assert error.value.status_code == 400


def test_a_profile_keeps_its_own_name_but_cannot_take_another(db):
    from fastapi import HTTPException

    from routes.user import update_user_profile
    from schemas.user import UserSettingsUpdate

    register(db, "first", "first@example.com")
    user = register(db)

    same = UserSettingsUpdate(username="tester", email="new@example.com")
    asyncio.run(update_user_profile(same, user, db))
    assert (user.username, user.email) == ("tester", "new@example.com")

    with pytest.raises(HTTPException, match="username is taken") as error:
        asyncio.run(update_user_profile(UserSettingsUpdate(username="first"), user, db))
    assert error.value.status_code == 400
    assert user.username == "tester"


def test_a_changed_password_follows_the_same_rule_as_the_first(db):
    from pydantic import ValidationError

    from schemas.user import UserSettingsUpdate

    with pytest.raises(ValidationError, match="at least 8 characters"):
        UserSettingsUpdate(password="short1")
    with pytest.raises(ValidationError, match="must contain digits"):
        UserSettingsUpdate(password="only letters")
    assert UserSettingsUpdate(password="").password == ""  # empty: nothing to change


def test_notifications_of_a_new_account_are_the_defaults(db):
    """The settings page used to get a 404 here and showed everything as switched off."""
    from models import UserPreferences
    from routes.preferences import get_trading_preferences
    from routes.settings import get_notification_settings, update_notification_settings
    from schemas.preferences import NotificationSettings

    user = register(db)
    assert get_notification_settings(db, user) == NotificationSettings()
    assert get_trading_preferences(user, db).default_timeframe == "1H"
    assert db.query(UserPreferences).filter_by(user_id=user.id).count() == 1

    changed = NotificationSettings(notify_on_signal=False)
    update_notification_settings(changed, db, user)
    assert get_notification_settings(db, user) == changed


def test_first_reads_at_the_same_moment_share_one_row(make_session, db):
    from models import UserPreferences
    from services.account_service import preferences_of

    user_id = register(db).id

    def other_request_is_faster(session, *_):
        with make_session() as other:
            other.add(UserPreferences(user_id=user_id, default_timeframe="1D"))
            other.commit()

    event.listen(db, "before_flush", other_request_is_faster, once=True)
    assert preferences_of(user_id, db).default_timeframe == "1D"
    assert db.query(UserPreferences).filter_by(user_id=user_id).count() == 1

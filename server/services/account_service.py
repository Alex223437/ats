"""Rules of user accounts that several routes share."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models.user import User
from models.user_preferences import UserPreferences

EMAIL_TAKEN = "A user with this email already exists"
USERNAME_TAKEN = "This username is taken, choose another one"


def ensure_available(
    db: Session,
    *,
    email: str | None = None,
    username: str | None = None,
    user_id: int | None = None,
) -> None:
    """Refuse an email or a username that belongs to another account.

    Both are unique in the database: without the check a taken one ends in a server error
    that tells the user nothing. ``user_id`` is the account being changed, if there is one.
    """
    for column, value, message in (
        (User.email, email, EMAIL_TAKEN),
        (User.username, username, USERNAME_TAKEN),
    ):
        if not value:
            continue
        owner = db.query(User.id).filter(column == value).first()
        if owner is not None and owner.id != user_id:
            raise HTTPException(status_code=400, detail=message)


def preferences_of(user_id: int, db: Session) -> UserPreferences:
    """The preferences of a user; a new account gets the defaults when they are first read."""
    query = db.query(UserPreferences).filter_by(user_id=user_id)
    preferences = query.first()
    if preferences is None:
        db.add(UserPreferences(user_id=user_id))
        try:
            db.commit()
        except IntegrityError:
            # The settings page reads both groups at once: the other request was faster.
            db.rollback()
        preferences = query.one()
    return preferences

"""Rules of user accounts that several routes share."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models.user import User
from models.user_preferences import UserPreferences

EMAIL_TAKEN = "A user with this email already exists"
USERNAME_TAKEN = "This username is taken, choose another one"


def _is_email(email: str):
    """Nobody has Ann@example.com and ann@example.com as two mailboxes."""
    return func.lower(User.email) == email.strip().lower()


def find_by_login(db: Session, login: str) -> User | None:
    """The account for an email or a username; an email always wins over a username."""
    by_email = db.query(User).filter(_is_email(login)).order_by(User.id).first()
    return by_email or db.query(User).filter(User.username == login.strip()).first()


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
    checks = []
    if email:
        checks.append((_is_email(email), EMAIL_TAKEN))
    if username:
        checks.append((User.username == username, USERNAME_TAKEN))
    for taken, message in checks:
        others = db.query(User.id).filter(taken)
        if user_id is not None:
            others = others.filter(User.id != user_id)
        if others.first() is not None:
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

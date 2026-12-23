"""Passwords and the signed token of a session (kept in an HttpOnly cookie)."""

from __future__ import annotations

import datetime as dt
import hashlib

from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from models.user import User

# Single source of configuration, shared with the cookie in routes/auth.py.
from settings import ACCESS_TOKEN_EXPIRE_MINUTES, ALGORITHM, require_secret_key

# bcrypt reads no further; the current version refuses a longer password with an error.
MAX_PASSWORD_BYTES = 72

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if len(plain_password.encode()) > MAX_PASSWORD_BYTES:
        return False
    return pwd_context.verify(plain_password, hashed_password)


def _password_mark(user: User) -> str:
    """Changes with the password, so a new one ends every other session of the account."""
    return hashlib.sha256(user.password.encode()).hexdigest()[:16]


def create_session_token(user: User) -> str:
    """Names the account by its id: the email can change and even pass to somebody else."""
    now = dt.datetime.now(dt.timezone.utc)
    claims = {
        "sub": str(user.id),
        "pwd": _password_mark(user),
        "exp": now + dt.timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(claims, require_secret_key(), algorithm=ALGORITHM)


def user_of_token(token: str, db: Session) -> User | None:
    """The account of a valid session, or None (expired, forged, or its password changed)."""
    try:
        claims = jwt.decode(token, require_secret_key(), algorithms=[ALGORITHM])
        user = db.get(User, int(claims["sub"]))
    except (JWTError, KeyError, ValueError):
        return None
    if user is None or claims.get("pwd") != _password_mark(user):
        return None
    return user

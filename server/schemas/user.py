from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr

MAX_USERNAME_LENGTH = 40


def check_password(password: str) -> str:
    """The rule for every password, the first one and a changed one."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if len(password.encode()) > 72:  # what bcrypt can take; letters with accents need two
        raise ValueError("Password is too long, use at most 72 characters")
    if not any(c.isalpha() for c in password):
        raise ValueError("Password must contain letters")
    if not any(c.isdigit() for c in password):
        raise ValueError("Password must contain digits")
    return password


def check_username(username: str) -> str:
    """People log in with either, so a username must not look like somebody's email."""
    username = username.strip()
    if not username:
        raise ValueError("Choose a username")
    if len(username) > MAX_USERNAME_LENGTH:
        raise ValueError(f"Username can have at most {MAX_USERNAME_LENGTH} characters")
    if "@" in username:
        raise ValueError("Username cannot contain @")
    return username


Password = Annotated[str, AfterValidator(check_password)]
Username = Annotated[str, AfterValidator(check_username)]


class UserCreate(BaseModel):
    username: Username
    email: EmailStr
    password: Password


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    created_at: datetime
    updated_at: datetime


class UserSettingsUpdate(BaseModel):
    username: Username | None = None
    email: EmailStr | None = None
    # Empty: the password stays as it is.
    password: Annotated[str | None, AfterValidator(lambda p: check_password(p) if p else p)] = None


class UserSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    username: str
    email: EmailStr
    created_at: datetime

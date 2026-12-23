from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from schemas.user import UserCreate, UserResponse
from services.account_service import ensure_available, find_by_login
from services.security import (
    create_session_token,
    get_password_hash,
    user_of_token,
    verify_password,
)
from settings import ACCESS_TOKEN_EXPIRE_MINUTES, auth_cookie_options

auth_router = APIRouter()

SESSION_COOKIE = "access_token"


def start_session(response: Response, user: User) -> None:
    """Give the browser a new session cookie; it lives as long as the token inside."""
    response.set_cookie(
        key=SESSION_COOKIE,
        value=create_session_token(user),
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        **auth_cookie_options(),
    )


def get_current_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = user_of_token(token, db)
    if user is None:
        raise HTTPException(status_code=401, detail="The session has ended, log in again")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@auth_router.post("/register")
def register_user(user: UserCreate, db: Annotated[Session, Depends(get_db)]):
    ensure_available(db, email=user.email, username=user.username)

    new_user = User(
        username=user.username, email=user.email, password=get_password_hash(user.password)
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {"message": "Registration successful", "user_id": new_user.id}


@auth_router.post("/token")
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    response: Response,
    db: Annotated[Session, Depends(get_db)],
):
    user = find_by_login(db, form_data.username)
    if user is None or not verify_password(form_data.password, user.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    start_session(response, user)
    return {"message": "Login successful"}


@auth_router.get("/users/me", response_model=UserResponse)
def read_users_me(current_user: CurrentUser):
    return current_user


@auth_router.get("/refresh")
def refresh_token(response: Response, user: CurrentUser):
    """A new token for a session that is still valid; the page asks while it is open."""
    start_session(response, user)
    return {"message": "Token refreshed"}


@auth_router.post("/logout")
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, **auth_cookie_options())
    return {"message": "Logged out"}

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from database import get_db
from routes.auth import CurrentUser, start_session
from schemas.user import UserSettingsResponse, UserSettingsUpdate
from services.account_service import ensure_available
from services.security import get_password_hash

user_router = APIRouter()


@user_router.get("/user/settings", response_model=UserSettingsResponse)
def get_user_settings(user: CurrentUser):
    return user


@user_router.put("/user/settings/profile", response_model=UserSettingsResponse)
def update_user_profile(
    settings: UserSettingsUpdate,
    response: Response,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
):
    """Change the username, email or password; what is left out stays as it is."""
    ensure_available(db, email=settings.email, username=settings.username, user_id=user.id)

    if settings.username:
        user.username = settings.username
    if settings.email:
        user.email = settings.email
    if settings.password:
        user.password = get_password_hash(settings.password)

    db.commit()
    db.refresh(user)
    # A new password ends every session of the account; this one goes on.
    start_session(response, user)
    return user

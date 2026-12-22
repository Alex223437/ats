from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import User
from routes.auth import get_current_user
from schemas.preferences import NotificationSettings
from services.account_service import preferences_of

settings_router = APIRouter(prefix="/settings", tags=["Settings"])


@settings_router.get("/notifications", response_model=NotificationSettings)
def get_notification_settings(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    prefs = preferences_of(user.id, db)
    return NotificationSettings(
        **{field: getattr(prefs, field) for field in NotificationSettings.model_fields}
    )


@settings_router.post("/notifications")
def update_notification_settings(
    settings: NotificationSettings,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
):
    prefs = preferences_of(user.id, db)
    for field, value in settings.model_dump().items():
        setattr(prefs, field, value)
    db.commit()
    return {"success": True, "message": "Notification settings updated"}

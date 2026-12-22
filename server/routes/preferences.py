from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from models import User
from routes.auth import get_current_user
from schemas.preferences import TradingPreferencesResponse, TradingPreferencesUpdate
from services.account_service import preferences_of

preferences_router = APIRouter(prefix="/settings/trading", tags=["Settings"])


@preferences_router.get("", response_model=TradingPreferencesResponse)
def get_trading_preferences(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return preferences_of(user.id, db)


@preferences_router.post("", response_model=TradingPreferencesResponse)
def update_trading_preferences(
    update: TradingPreferencesUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    prefs = preferences_of(user.id, db)
    for field, value in update.model_dump(exclude_unset=True).items():
        setattr(prefs, field, value)

    db.commit()
    db.refresh(prefs)
    return prefs

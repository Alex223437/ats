import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from routes.auth import CurrentUser
from schemas.ticker import Ticker
from services.analytics_service import analyse

analytics_router = APIRouter()


@analytics_router.get("/analytics")
def get_analytics(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    strategy_id: int | None = None,
    ticker: Ticker | None = None,
    start_date: dt.date | None = None,
    end_date: dt.date | None = None,
):
    """What the strategies earned and the orders behind it; both dates are included."""
    return analyse(user.id, db, strategy_id, ticker, start_date, end_date)

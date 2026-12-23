import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from database import get_db
from models.signal_log import SignalLog
from routes.auth import CurrentUser
from services.orders import utcnow

signals_router = APIRouter(prefix="/signals", tags=["Signals"])


@signals_router.get("/recent")
def get_recent_signals(user: CurrentUser, db: Annotated[Session, Depends(get_db)]):
    """The latest signals of the last three days, so a Monday still shows Friday."""
    signals = (
        db.query(SignalLog)
        .filter(
            SignalLog.user_id == user.id,
            SignalLog.created_at >= utcnow() - dt.timedelta(days=3),
        )
        .options(joinedload(SignalLog.strategy))
        .order_by(SignalLog.created_at.desc(), SignalLog.id.desc())
        .limit(20)
    )
    return [
        {
            "ticker": signal.ticker,
            "action": signal.action,
            "strategy_title": signal.strategy.title,
            "created_at": signal.created_at,
        }
        for signal in signals
    ]

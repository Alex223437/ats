from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from lab.data import AlpacaError
from models import Strategy, User
from routes.auth import get_current_user
from schemas.backtest import BacktestRequest
from services.backtest_engine import BacktestError, compare

backtest_router = APIRouter(prefix="/backtest", tags=["Backtest"])


@backtest_router.post("/run")
def run_backtest_endpoint(
    request: BacktestRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Backtest the strategies on the same days and costs and compare them with buy-and-hold."""
    ids = list(dict.fromkeys(request.strategy_ids))
    found = db.query(Strategy).filter(Strategy.id.in_(ids), Strategy.user_id == user.id).all()
    by_id = {s.id: s for s in found}
    if len(by_id) < len(ids):
        raise HTTPException(status_code=404, detail="Strategy not found")
    try:
        return compare(
            [by_id[i] for i in ids],
            request.ticker.strip().upper(),
            request.start_date,
            request.end_date,
            user.id,
            allow_short=request.allow_short,
            slippage_bps=request.slippage_bps,
        )
    except BacktestError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except AlpacaError as e:
        print(f"Backtest data for {request.ticker}: {e}")
        raise HTTPException(
            status_code=502, detail="The market data service did not answer, try again."
        ) from e

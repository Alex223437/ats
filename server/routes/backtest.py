from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from routes.auth import get_current_user
from database import get_db
from models import User
from typing import List
from schemas.backtest import (
    BacktestRequest,
    BacktestResponse,
    BacktestMetrics,
    EquityPoint,
    BacktestTrade
)
from services.backtest_engine import run_backtest

backtest_router = APIRouter(prefix="/backtest", tags=["Backtest"])

@backtest_router.post("/run", response_model=List[BacktestResponse])
def run_backtest_endpoint(
    request: BacktestRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        results = []
        strategy_ids = request.strategy_ids or ([request.strategy_id] if request.strategy_id else [])
        
        for strategy_id in strategy_ids:
            result = run_backtest(strategy_id, request, user.id, db)

            metrics = BacktestMetrics(**result["metrics"])
            equity_curve = [EquityPoint(**pt) for pt in result["equity_curve"]]
            trades = [BacktestTrade(**t) for t in result["trades"]]

            results.append(BacktestResponse(
                id=strategy_id,
                metrics=metrics,
                equity_curve=equity_curve,
                trades=trades
            ))

        return results

    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


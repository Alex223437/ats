from typing import Annotated

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models.signal_log import SignalLog
from models.strategy import Strategy
from models.strategy_ticker import StrategyTicker
from routes.auth import CurrentUser
from schemas.ticker import Ticker
from services.prices import daily_prices, daily_prices_of

stock_router = APIRouter()


def last_signal(strategy_id: int, ticker: str, db: Session) -> str | None:
    """What a strategy said about a ticker at its last check."""
    log = (
        db.query(SignalLog)
        .filter(SignalLog.strategy_id == strategy_id, SignalLog.ticker == ticker)
        .order_by(SignalLog.created_at.desc())
        .first()
    )
    return log.action.upper() if log and log.action else None


@stock_router.get("/api/data/{ticker}")
def get_stock_data(ticker: Ticker, user: CurrentUser):
    """A year of daily closing prices for the chart."""
    prices = daily_prices(ticker)
    if prices is None:
        raise HTTPException(status_code=503, detail=f"There are no prices of {ticker} right now")
    closes = zip(prices.index.strftime("%Y-%m-%d"), prices["close"], strict=True)
    return {"data": [{"Date": day, "Close": float(close)} for day, close in closes]}


def _rounded(value: float) -> float | None:
    return None if pd.isna(value) else round(float(value), 2)


@stock_router.get("/stocks/overview")
def get_stock_overview(user: CurrentUser, db: Annotated[Session, Depends(get_db)]):
    """Last price and indicators of every ticker the user watches, and who trades it."""
    prices = daily_prices_of(stock.ticker for stock in user.stocks)
    overview = []
    for stock in user.stocks:
        strategy = (
            db.query(Strategy)
            .join(StrategyTicker, Strategy.id == StrategyTicker.strategy_id)
            .filter(
                Strategy.user_id == user.id,
                Strategy.is_enabled.is_(True),
                StrategyTicker.user_stock_id == stock.id,
            )
            .order_by(Strategy.id)
            .first()
        )
        bars = prices[stock.ticker]
        last = None if bars is None else bars.iloc[-1]
        overview.append(
            {
                "symbol": stock.ticker,
                "price": None if last is None else _rounded(last["close"]),
                "rsi": None if last is None else _rounded(last["rsi"]),
                "ema_10": None if last is None else _rounded(last["ema_10"]),
                "strategy": strategy.title if strategy else None,
                "signal": last_signal(strategy.id, stock.ticker, db) if strategy else None,
            }
        )
    return overview

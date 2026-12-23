from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models.stock import UserStock
from models.strategy import Strategy
from models.strategy_ticker import StrategyTicker
from routes.auth import CurrentUser
from schemas.ticker import Ticker

user_stock_router = APIRouter(prefix="/users/me/stocks", tags=["user_stocks"])


@user_stock_router.get("/")
def get_user_stocks(user: CurrentUser):
    """The watchlist, in the order the tickers were added."""
    return {"stocks": [stock.ticker for stock in user.stocks]}


@user_stock_router.post("/add")
def add_user_stock(ticker: Ticker, user: CurrentUser, db: Annotated[Session, Depends(get_db)]):
    if any(stock.ticker == ticker for stock in user.stocks):
        raise HTTPException(status_code=400, detail=f"{ticker} is already in your watchlist")

    db.add(UserStock(user_id=user.id, ticker=ticker))
    db.commit()
    return {"message": "Stock added successfully"}


@user_stock_router.delete("/remove")
def remove_user_stock(ticker: Ticker, user: CurrentUser, db: Annotated[Session, Depends(get_db)]):
    """Remove a ticker, also from the strategies that are stopped.

    A running strategy keeps it: without the ticker it would never sell what it holds.
    """
    stock = db.query(UserStock).filter_by(user_id=user.id, ticker=ticker).first()
    if stock is None:
        raise HTTPException(status_code=404, detail=f"{ticker} is not in your watchlist")

    running = (
        db.query(Strategy.title)
        .join(StrategyTicker, StrategyTicker.strategy_id == Strategy.id)
        .filter(StrategyTicker.user_stock_id == stock.id, Strategy.is_enabled.is_(True))
        .order_by(Strategy.id)
        .first()
    )
    if running is not None:
        raise HTTPException(
            status_code=400,
            detail=f"{ticker} is traded by the running strategy {running.title}, stop it first",
        )

    db.delete(stock)
    db.commit()
    return {"message": "Stock removed successfully"}

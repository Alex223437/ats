from itertools import groupby
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from database import get_db
from lab.data import AlpacaError
from models.signal_log import SignalLog
from models.stock import UserStock
from models.strategy import Strategy
from models.strategy_ticker import StrategyTicker
from models.trade_log import TradeLog
from routes.auth import CurrentUser
from schemas.strategy import (
    CustomStrategyCreate,
    StrategyCreate,
    StrategyResponse,
    StrategyTickerLink,
)
from services import network
from services.orders import settle, utcnow

strategy_router = APIRouter()

Database = Annotated[Session, Depends(get_db)]
TRAINING = ("training_ticker", "training_from_date", "training_to_date")


def own_strategy(strategy_id: int, user: CurrentUser, db: Database) -> Strategy:
    strategy = db.query(Strategy).filter_by(id=strategy_id, user_id=user.id).first()
    if strategy is None:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return strategy


OwnStrategy = Annotated[Strategy, Depends(own_strategy)]


@strategy_router.get("/strategies", response_model=list[StrategyResponse])
def get_strategies(user: CurrentUser, db: Database):
    """The strategies with the last signal and the position of each of their tickers."""
    links = joinedload(Strategy.tickers).joinedload(StrategyTicker.user_stock)
    strategies = (
        db.query(Strategy).filter_by(user_id=user.id).options(links).order_by(Strategy.id).all()
    )
    answers = {s.id: StrategyResponse.model_validate(s) for s in strategies}

    latest = (
        db.query(func.max(SignalLog.id))
        .filter(SignalLog.user_id == user.id)
        .group_by(SignalLog.strategy_id, SignalLog.ticker)
    )
    for signal in db.query(SignalLog).filter(SignalLog.id.in_(latest)):
        if signal.ticker in answers[signal.strategy_id].tickers:
            answers[signal.strategy_id].last_signals[signal.ticker] = signal.action

    orders = (
        db.query(TradeLog)
        .filter_by(user_id=user.id)
        .order_by(TradeLog.strategy_id, TradeLog.symbol)
    )
    for (strategy_id, symbol), group in groupby(orders, lambda t: (t.strategy_id, t.symbol)):
        held = settle(group).quantity
        if held:
            answers[strategy_id].holds[symbol] = held
    return list(answers.values())


def _fields(settings: StrategyCreate) -> dict:
    fields = settings.model_dump()
    if isinstance(settings, CustomStrategyCreate):
        # Zero means no stop loss or take profit.
        for name in ("stop_loss", "take_profit"):
            fields[name] = fields[name] or None
    return fields


@strategy_router.post("/strategies", response_model=StrategyResponse)
def create_strategy(settings: StrategyCreate, user: CurrentUser, db: Database):
    strategy = Strategy(**_fields(settings), user_id=user.id)
    db.add(strategy)
    db.commit()
    return strategy


def _refuse_while_running(strategy: Strategy) -> None:
    if strategy.is_enabled:
        raise HTTPException(status_code=400, detail="Stop the strategy to change it")


@strategy_router.put("/strategies/{strategy_id}", response_model=StrategyResponse)
def update_strategy(settings: StrategyCreate, strategy: OwnStrategy, db: Database):
    _refuse_while_running(strategy)
    if settings.strategy_type != strategy.strategy_type:
        raise HTTPException(status_code=400, detail="A saved strategy keeps its kind")
    fields = _fields(settings)
    if any(name in fields and fields[name] != getattr(strategy, name) for name in TRAINING):
        # A network trained on something else is not the one the settings describe.
        network.delete(strategy.id)
        strategy.last_trained_at = None
    for name, value in fields.items():
        setattr(strategy, name, value)
    db.commit()
    return strategy


@strategy_router.delete("/strategies/{strategy_id}")
def delete_strategy(strategy: OwnStrategy, db: Database):
    _refuse_while_running(strategy)
    strategy_id = strategy.id
    db.delete(strategy)
    db.commit()
    network.delete(strategy_id)
    return {"message": "Strategy deleted"}


@strategy_router.put("/strategies/{strategy_id}/enable")
def enable_strategy(strategy: OwnStrategy, db: Database):
    if not strategy.tickers:
        raise HTTPException(status_code=400, detail="Pick a ticker and save before starting")
    if strategy.strategy_type == "ml_tf" and not network.exists(strategy.id):
        raise HTTPException(status_code=400, detail="Train the network before starting")
    strategy.is_enabled = True
    # Checked within a minute, without what was wrong last time.
    strategy.last_checked = strategy.last_error = None
    db.commit()
    return {"message": "Strategy started"}


@strategy_router.put("/strategies/{strategy_id}/disable")
def disable_strategy(strategy: OwnStrategy, db: Database):
    strategy.is_enabled = False
    strategy.last_error = None
    db.commit()
    return {"message": "Strategy stopped"}


@strategy_router.post("/strategies/{strategy_id}/tickers")
def assign_tickers_to_strategy(chosen: StrategyTickerLink, strategy: OwnStrategy, db: Database):
    """Set the tickers of a strategy; the ones it keeps also keep their position."""
    _refuse_while_running(strategy)
    tickers = list(dict.fromkeys(chosen.tickers))
    if strategy.strategy_type == "ml_tf" and tickers not in ([], [strategy.training_ticker]):
        raise HTTPException(
            status_code=400, detail="A network trades only the ticker it was trained on"
        )
    stocks = db.query(UserStock).filter_by(user_id=strategy.user_id)
    watched = {stock.ticker: stock for stock in stocks}
    unknown = [ticker for ticker in tickers if ticker not in watched]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Not in your watchlist: {', '.join(unknown)}")
    links = {link.user_stock.ticker: link for link in strategy.tickers}
    strategy.tickers = [
        links.get(ticker) or StrategyTicker(user_stock=watched[ticker]) for ticker in tickers
    ]
    db.commit()
    return {"message": f"{len(tickers)} tickers linked to strategy"}


@strategy_router.get("/strategies/{strategy_id}/logs")
def get_strategy_logs(
    strategy: OwnStrategy, db: Database, limit: Annotated[int, Query(ge=1, le=200)] = 50
):
    """What the strategy signaled and what came of it, the latest first."""
    logs = (
        db.query(SignalLog)
        .filter_by(strategy_id=strategy.id)
        .order_by(SignalLog.created_at.desc(), SignalLog.id.desc())
        .limit(limit)
    )
    fields = ("id", "ticker", "action", "price", "executed", "result", "created_at", "debug_data")
    return [{name: getattr(log, name) for name in fields} for log in logs]


@strategy_router.post("/strategies/{strategy_id}/train")
def train_strategy_model(strategy: OwnStrategy, db: Database):
    """Train the network of a strategy; it takes a minute or two."""
    _refuse_while_running(strategy)
    if strategy.strategy_type != "ml_tf":
        raise HTTPException(status_code=400, detail="This strategy has no network")
    try:
        bars = network.training_bars(*(getattr(strategy, name) for name in TRAINING))
        network.train(strategy.id, bars)
    except network.NetworkError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except AlpacaError as error:
        print(f"Training of strategy {strategy.id}: {error}")
        raise HTTPException(
            status_code=502, detail="The price service did not answer, try again"
        ) from error
    strategy.last_trained_at = utcnow()
    db.commit()
    return {"message": "Training completed"}


@strategy_router.delete("/strategies/{strategy_id}/model")
def delete_trained_model(strategy: OwnStrategy, db: Database):
    _refuse_while_running(strategy)
    network.delete(strategy.id)
    strategy.last_trained_at = None
    db.commit()
    return {"message": "Network deleted"}

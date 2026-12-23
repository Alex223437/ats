"""Orders of the strategies: sent to Alpaca, followed to their fill, and what they earned.

An order is written down before it is sent and carries an id of ours (``client_order_id``),
so an answer that got lost is found out at the next check instead of being sent twice. What
a strategy holds is the sum of the fills of its own orders: shares the user bought by hand,
or another strategy, are not its to sell.

Stop loss and take profit are orders of their own that wait at Alpaca. They have to be
canceled before a signal can sell the shares they keep reserved.
"""

from __future__ import annotations

import datetime as dt
import time
import traceback
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from models import SignalLog, StrategyTicker, TradeLog, User, UserBroker, UserStock
from services.account_service import preferences_of
from services.alpaca import AlpacaAccount, BrokerError, BrokerUnavailable, account_of
from services.email_service import send_order_filled_notification

# "lost": sent, but Alpaca does not know the order.
FINISHED = ("filled", "canceled", "expired", "rejected", "replaced", "lost")

SIGNAL = "signal"
STOP_LOSS, TAKE_PROFIT = "stop loss", "take profit"
BY_HAND = "closed by hand"

SHARE_DECIMALS = 9  # as at Alpaca
CANCEL_ATTEMPTS, CANCEL_PAUSE = 8, 0.5


@dataclass(frozen=True)
class Position:
    """Shares (negative when sold short) and the average price they were got for."""

    quantity: float = 0.0
    average: float = 0.0


def utcnow() -> dt.datetime:
    """Now in UTC without a zone, as the database stores times."""
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


def settle(trades: Iterable[TradeLog]) -> Position:
    """Replay the fills of one strategy on one ticker and set what each exit earned."""
    quantity = average = 0.0
    for trade in sorted(trades, key=lambda t: (t.filled_at or dt.datetime.max, t.id)):
        trade.pnl = None
        if not trade.filled_quantity:
            continue
        change = trade.filled_quantity if trade.action == "buy" else -trade.filled_quantity
        left = round(quantity + change, SHARE_DECIMALS)
        if quantity * change < 0:
            closed = min(abs(change), abs(quantity))
            gain = trade.price - average if quantity > 0 else average - trade.price
            if trade.reason != BY_HAND:  # at a price nobody told us
                trade.pnl = round(closed * gain, 2)
            if quantity * left < 0:  # more than was held: the rest opens the other way
                average = trade.price
        else:
            average = (abs(quantity) * average + abs(change) * trade.price) / abs(left)
        quantity = left
    return Position(quantity, average if quantity else 0.0)


def trades_of(strategy_id: int, symbol: str, db: Session) -> list[TradeLog]:
    return db.query(TradeLog).filter_by(strategy_id=strategy_id, symbol=symbol).all()


def _kept_by_alpaca(trade: TradeLog) -> bool:
    """A stop loss or a take profit that came with a purchase; our own orders have our id."""
    return trade.reason in (STOP_LOSS, TAKE_PROFIT) and trade.client_order_id is None


def waiting(trades: Iterable[TradeLog]) -> bool:
    """Whether an order we sent is still on its way (what Alpaca keeps can wait for weeks)."""
    return any(t.status not in FINISHED and not _kept_by_alpaca(t) for t in trades)


# --- sending -----------------------------------------------------------------------------


def place(
    link: StrategyTicker,
    order: Mapping[str, Any],
    price: float,
    account: AlpacaAccount,
    db: Session,
    signal: SignalLog | None = None,
    reason: str = SIGNAL,
) -> TradeLog:
    """Send an order of a strategy; ``BrokerError`` carries the reason if it is refused.

    With ``BrokerUnavailable`` it may still have got through: it stays "pending" and
    ``follow`` asks for it at the next check.
    """
    shares = float(order.get("qty") or float(order["notional"]) / price)
    trade = TradeLog(
        user_id=link.strategy.user_id,
        strategy_id=link.strategy_id,
        signal_id=signal.id if signal else None,
        symbol=order["symbol"],
        action=order["side"],
        reason=reason,
        quantity=round(shares, SHARE_DECIMALS),
        price=price,
        status="pending",
        client_order_id=f"ats-{uuid.uuid4().hex}",
        timestamp=utcnow(),
    )
    db.add(trade)
    db.commit()
    try:
        placed = account.submit({**order, "client_order_id": trade.client_order_id})
    except BrokerError as refusal:
        if refusal.status < 500:
            trade.status = "rejected"
            db.commit()
        raise
    _write_down(trade, placed)
    db.commit()
    _write_down_exits(trade, placed, account, db)
    return trade


def _write_down_exits(
    trade: TradeLog, order: Mapping[str, Any], account: AlpacaAccount, db: Session
) -> None:
    """The stop loss and the take profit Alpaca keeps for an order, as orders of their own."""
    if order.get("order_class") in ("bracket", "oto"):
        legs = order.get("legs") or account.order(order["id"]).get("legs") or []
        db.add_all(_exit_order(trade, leg) for leg in legs)
        db.commit()


def _exit_order(entry: TradeLog, leg: Mapping[str, Any]) -> TradeLog:
    """The stop loss or the take profit that Alpaca keeps for a bought position."""
    stop = leg["type"].startswith("stop")
    exit_order = TradeLog(
        user_id=entry.user_id,
        strategy_id=entry.strategy_id,
        signal_id=entry.signal_id,
        symbol=entry.symbol,
        action=leg["side"],
        reason=STOP_LOSS if stop else TAKE_PROFIT,
        quantity=float(leg["qty"]),
        price=float(leg["stop_price"] if stop else leg["limit_price"]),
        timestamp=entry.timestamp,
    )
    _write_down(exit_order, leg)
    return exit_order


# --- following ---------------------------------------------------------------------------


def _write_down(trade: TradeLog, order: Mapping[str, Any]) -> None:
    trade.broker_order_id = order["id"]
    trade.status = order["status"]
    trade.filled_quantity = float(order.get("filled_qty") or 0)
    if trade.filled_quantity:
        trade.price = float(order["filled_avg_price"])
        at = order.get("filled_at") or order.get("updated_at")
        trade.filled_at = (
            pd.Timestamp(at).floor("us").tz_convert(None).to_pydatetime() if at else utcnow()
        )


def follow(trade: TradeLog, account: AlpacaAccount, db: Session) -> None:
    """Ask Alpaca what became of an order, write it down and tell the user about a fill."""
    unanswered = trade.broker_order_id is None
    try:
        if trade.broker_order_id:
            order = account.order(trade.broker_order_id)
        else:
            order = account.order_by_client_id(trade.client_order_id)
    except BrokerError as error:
        if error.status != 404:
            raise
        order = None
    if order is None:
        trade.status = "lost"
    else:
        _write_down(trade, order)
    if unanswered and order is not None:
        _write_down_exits(trade, order, account, db)
    if unanswered and trade.signal_id:
        signal = db.get(SignalLog, trade.signal_id)
        signal.executed = order is not None
        signal.result = f"Order sent: {trade.action}." if order else "The order got lost."

    position = settle(trades_of(trade.strategy_id, trade.symbol, db))
    never_filled = trade.status in FINISHED and not trade.filled_quantity
    if never_filled and not position.quantity and not _kept_by_alpaca(trade):
        _give_up_target(trade, db)
    db.commit()
    if trade.status == "filled":
        _tell(trade, db)


def _give_up_target(trade: TradeLog, db: Session) -> None:
    """An entry that never filled: the next signal may try again."""
    links = (
        db.query(StrategyTicker)
        .join(UserStock)
        .filter(StrategyTicker.strategy_id == trade.strategy_id, UserStock.ticker == trade.symbol)
    )
    for link in links:
        link.target = 0


def _tell(trade: TradeLog, db: Session) -> None:
    preferences = preferences_of(trade.user_id, db)
    if preferences.email_alerts_enabled and preferences.notify_on_order_filled:
        send_order_filled_notification(
            db.get(User, trade.user_id).email,
            trade.symbol,
            trade.action,
            trade.price,
            trade.filled_quantity,
            trade.strategy.title,
        )


def follow_orders(db: Session) -> None:
    """Look after every order that is not finished, of all strategies."""
    unfinished = db.query(TradeLog).filter(TradeLog.status.notin_(FINISHED)).order_by(TradeLog.id)
    accounts: dict[int, AlpacaAccount | None] = {}
    for trade in unfinished.all():
        if trade.user_id not in accounts:
            broker = db.query(UserBroker).filter_by(user_id=trade.user_id).first()
            try:
                accounts[trade.user_id] = account_of(broker) if broker else None
            except BrokerError:
                accounts[trade.user_id] = None
        account = accounts[trade.user_id]
        if account is None:
            continue
        try:
            follow(trade, account, db)
        except BrokerError as error:
            db.rollback()
            print(f"Order {trade.id} of strategy {trade.strategy_id}: {error}")
            accounts[trade.user_id] = None  # the next minute is soon enough
        except Exception:  # the next order belongs to somebody else
            db.rollback()
            print(f"Order {trade.id} could not be followed:\n{traceback.format_exc()}")


# --- what is held ------------------------------------------------------------------------


def _held_at_broker(symbol: str, account: AlpacaAccount) -> float:
    return next((float(p["qty"]) for p in account.positions() if p["symbol"] == symbol), 0.0)


def _within(own: float, real: float) -> float:
    """The part of our own shares that the account still has."""
    return max(0.0, min(own, real)) if own > 0 else min(0.0, max(own, real))


def holding(
    link: StrategyTicker, symbol: str, price: float, account: AlpacaAccount, db: Session
) -> tuple[Position, float]:
    """What the strategy holds of a ticker, and what the whole account holds of it.

    When the account has less than the orders say, the user sold it: that is written down, so
    the strategy does not sell what is not there.
    """
    trades = trades_of(link.strategy_id, symbol, db)
    own, real = settle(trades), _held_at_broker(symbol, account)
    if own.quantity and _within(own.quantity, real) != own.quantity:
        # A stop loss may have been filled between the two questions.
        for trade in trades:
            if trade.status not in FINISHED:
                follow(trade, account, db)
        own, real = settle(trades), _held_at_broker(symbol, account)
        missing = round(own.quantity - _within(own.quantity, real), SHARE_DECIMALS)
        if missing:
            db.add(
                TradeLog(
                    user_id=link.strategy.user_id,
                    strategy_id=link.strategy_id,
                    symbol=symbol,
                    action="sell" if missing > 0 else "buy",
                    reason=BY_HAND,
                    quantity=abs(missing),
                    filled_quantity=abs(missing),
                    price=price,
                    status="filled",
                    timestamp=utcnow(),
                    filled_at=utcnow(),
                )
            )
            db.commit()
            own = settle(trades_of(link.strategy_id, symbol, db))
    return own, real


def release(link: StrategyTicker, symbol: str, account: AlpacaAccount, db: Session) -> None:
    """Cancel the stop loss and the take profit, whose shares cannot be sold otherwise."""
    exits = [
        trade
        for trade in trades_of(link.strategy_id, symbol, db)
        if _kept_by_alpaca(trade) and trade.status not in FINISHED
    ]
    for trade in exits:
        try:
            account.cancel(trade.broker_order_id)
        except BrokerError as error:
            if error.status >= 500:
                raise
            # Filled or canceled in the meantime: the answer below tells.
    for attempt in range(CANCEL_ATTEMPTS):
        exits = [trade for trade in exits if trade.status not in FINISHED]
        if not exits:
            return
        if attempt:
            time.sleep(CANCEL_PAUSE)
        for trade in exits:
            follow(trade, account, db)
    if any(trade.status not in FINISHED for trade in exits):
        raise BrokerUnavailable("Alpaca is still canceling the stop loss, trying again soon.")

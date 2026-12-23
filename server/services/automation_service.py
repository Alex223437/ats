"""The automation: checks the running strategies and acts on their signals.

A signal moves the position a strategy asks for one step, exactly as in the backtest
(``target_positions``): a buy from out to long, a sell from long to out, and to short only
where the strategy allows it. Orders follow from the step, so a strategy sells what it holds
whatever unit its purchases are sized in, does not buy twice, and after a stop loss waits
for a sell signal before it buys again.

Only fully automatic strategies place orders. The others record a signal once, when it
appears, and email it.

One strategy never stops the others: what goes wrong is written to it (``last_error``) for
its owner, and the next one is checked.
"""

from __future__ import annotations

import datetime as dt
import math
import traceback
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from database import SessionLocal
from lab.data import AlpacaError
from models import SignalLog, Strategy, StrategyTicker, TradeLog, UserBroker
from services.account_service import preferences_of
from services.alpaca import AlpacaAccount, BrokerError, BrokerUnavailable, account_of
from services.backtest_engine import ML_STOP_LOSS, ML_TAKE_PROFIT
from services.email_service import send_error_notification, send_signal_notification
from services.orders import (
    SIGNAL,
    STOP_LOSS,
    TAKE_PROFIT,
    Position,
    follow_orders,
    holding,
    place,
    release,
    trades_of,
    utcnow,
    waiting,
)
from services.signals import NoSignals, Signal, network_signal, rule_signal

TRADES = "FullAuto"
INTERVALS = {
    "1 Minute": dt.timedelta(minutes=1),
    "5 Minutes": dt.timedelta(minutes=5),
    "15 Minutes": dt.timedelta(minutes=15),
    "1 Hour": dt.timedelta(hours=1),
    "1 Day": dt.timedelta(days=1),
}
# The scheduler ticks every minute, give or take: a tick a moment early still counts.
TOLERANCE = dt.timedelta(seconds=10)
MIN_ORDER = 1.0  # dollars, at Alpaca


def _now() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC")


def is_due(strategy: Strategy, now: dt.datetime) -> bool:
    interval = INTERVALS.get(strategy.market_check_frequency, INTERVALS["1 Hour"])
    return strategy.last_checked is None or now - strategy.last_checked >= interval - TOLERANCE


def check_and_run_strategies() -> None:
    """One tick of the scheduler: look after the orders, then check the strategies due."""
    now = utcnow()
    with SessionLocal() as db:
        follow_orders(db)
        running = db.query(Strategy).filter(Strategy.is_enabled.is_(True)).order_by(Strategy.id)
        due = [strategy.id for strategy in running if is_due(strategy, now)]
    for strategy_id in due:
        try:
            with SessionLocal() as db:
                strategy = db.get(Strategy, strategy_id)
                if strategy is not None and strategy.is_enabled:  # not stopped meanwhile
                    check_strategy(strategy, now, db)
        except Exception:  # the next strategy belongs to somebody else
            print(f"Strategy {strategy_id} could not be checked:\n{traceback.format_exc()}")


def check_strategy(strategy: Strategy, now: dt.datetime, db: Session) -> None:
    """Check every ticker of a strategy and note what went wrong."""
    errors, again = [], False
    account = None
    if strategy.automation_mode == TRADES:
        try:
            account = _account(strategy, db)
        except BrokerError as error:
            _finish(strategy, str(error), now, db)
            return
    for link in strategy.tickers:
        ticker = link.user_stock.ticker
        try:
            check_ticker(strategy, link, ticker, account, db)
        except (NoSignals, BrokerError) as error:
            errors.append(f"{ticker}: {error}")
            again = again or isinstance(error, BrokerUnavailable)
        except AlpacaError as error:
            print(f"Prices of {ticker}: {error}")
            errors.append(f"{ticker}: the price service did not answer.")
            again = True
        except Exception:
            print(f"Strategy {strategy.id}, {ticker}:\n{traceback.format_exc()}")
            errors.append(f"{ticker}: the check failed, it is a mistake in ATS.")
        db.rollback()  # what was decided is committed, a half of it is not
    # What did not answer is asked again in a minute, not after the whole interval.
    _finish(strategy, " ".join(errors) or None, None if again else now, db)


def _account(strategy: Strategy, db: Session) -> AlpacaAccount:
    broker = db.query(UserBroker).filter_by(user_id=strategy.user_id).first()
    if broker is None:
        raise BrokerError(404, "No broker is connected, connect Alpaca in settings.")
    return account_of(broker)


def _finish(strategy: Strategy, error: str | None, now: dt.datetime | None, db: Session) -> None:
    is_new = error is not None and error != strategy.last_error
    strategy.last_error = error
    if now is not None:
        strategy.last_checked = now
    db.commit()
    preferences = preferences_of(strategy.user_id, db)
    if is_new and preferences.email_alerts_enabled and preferences.notify_on_error:
        send_error_notification(strategy.user.email, strategy.title, error)


# --- one ticker --------------------------------------------------------------------------


def check_ticker(
    strategy: Strategy,
    link: StrategyTicker,
    ticker: str,
    account: AlpacaAccount | None,
    db: Session,
) -> None:
    """Act on the signal of a ticker; without an account the signal is only recorded."""
    if account and waiting(trades_of(strategy.id, ticker, db)):
        return  # the last order has not been filled yet

    network = strategy.strategy_type == "ml_tf"
    signal, price = (network_signal if network else rule_signal)(strategy, ticker, _now())
    if account is None:
        if signal and _is_news(signal, _last(strategy, ticker, db)):
            _record(strategy, ticker, signal, price, "Orders are off, nothing was sent.", db)
            _tell(strategy, ticker, signal.action, price, None, db)
        return

    position, real = holding(link, ticker, price, account, db)
    if position.quantity:
        link.target = 1 if position.quantity > 0 else -1
        db.commit()
        reason = _network_exit(position, price) if network else None
        if reason:
            _exit(strategy, link, ticker, price, reason, account, db)
            return
    if signal is None:
        return

    last = _last(strategy, ticker, db)
    floor = -1 if strategy.allow_short else 0
    step = link.target + 1 if signal.action == "buy" else link.target - 1
    target = min(max(step, floor), 1)
    if target == link.target:
        if _is_news(signal, last):
            _record(strategy, ticker, signal, price, _why_nothing(signal, position), db)
        return
    if _was_answered(signal, last, db):
        return  # this bar had its try, the next one gets another

    if target == 0:
        release(link, ticker, account, db)
        position, _ = holding(link, ticker, price, account, db)
        if not position.quantity:
            link.target = 0
            _record(strategy, ticker, signal, price, "Nothing is left of the position.", db)
            return
        order = _closing_order(ticker, position)
    else:
        order = _opening_order(strategy, ticker, price, target, real, account)
    _act(strategy, link, ticker, signal, price, target, order, account, db)


def _act(strategy, link, ticker, signal, price, target, order, account, db) -> None:
    """Record the signal, send its order and move the target; a refusal takes both back."""
    entry = _record(strategy, ticker, signal, price, None, db)
    before, link.target = link.target, target
    try:
        place(link, order, price, account, db, entry)
    except BrokerUnavailable:
        entry.result = "Alpaca did not answer, the order is being looked for."
        db.commit()
        raise
    except BrokerError as refusal:
        text = str(refusal)
        link.target, entry.result = before, text[:1].upper() + text[1:]
        db.commit()
        raise
    entry.executed, entry.result = True, _sent(order)
    db.commit()
    _tell(strategy, ticker, signal.action, price, entry.result, db)


def _exit(strategy, link, ticker, price, reason, account, db) -> None:
    """The network's own stop loss or take profit; the target stays, as in the backtest."""
    position, _ = holding(link, ticker, price, account, db)
    order = _closing_order(ticker, position)
    trade = place(link, order, price, account, db, reason=reason)
    signal = Signal(trade.action, utcnow().isoformat(), utcnow().isoformat(), {"Reason": reason})
    entry = _record(strategy, ticker, signal, price, f"{reason.capitalize()}. {_sent(order)}", db)
    entry.executed, trade.signal_id = True, entry.id
    db.commit()
    _tell(strategy, ticker, trade.action, price, entry.result, db)


def _network_exit(position: Position, price: float) -> str | None:
    change = (price / position.average - 1) * (1 if position.quantity > 0 else -1)
    if change >= ML_TAKE_PROFIT:
        return TAKE_PROFIT
    return STOP_LOSS if change <= -ML_STOP_LOSS else None


# --- orders ------------------------------------------------------------------------------


def _closing_order(ticker: str, position: Position) -> dict[str, Any]:
    return {
        "symbol": ticker,
        "side": "sell" if position.quantity > 0 else "buy",
        "type": "market",
        "time_in_force": "day",
        "qty": _number(abs(position.quantity)),
    }


def _opening_order(
    strategy: Strategy,
    ticker: str,
    price: float,
    direction: int,
    real: float,
    account: AlpacaAccount,
) -> dict[str, Any]:
    """An order for the size of the strategy, with its stop loss and take profit."""
    if real * direction < 0:
        raise BrokerError(409, "the account holds the opposite position, nothing was ordered.")
    order: dict[str, Any] = {
        "symbol": ticker,
        "side": "buy" if direction > 0 else "sell",
        "type": "market",
        "time_in_force": "day",
    }
    if strategy.use_notional or strategy.use_balance_percent:
        amount = strategy.trade_amount
        if not strategy.use_notional:
            amount = float(account.account()["cash"]) * strategy.trade_amount / 100
        if amount < MIN_ORDER:
            raise BrokerError(400, "there is not enough cash for an order.")
        return {**order, "notional": f"{math.floor(amount * 100) / 100:.2f}"}

    order["qty"] = _number(strategy.trade_amount)
    stop, take = _exit_prices(strategy, price, direction)
    if stop is None and take is None:
        return order
    order["order_class"] = "bracket" if stop and take else "oto"
    # Both exits inherit it: with "day" the protection would end with the first day.
    order["time_in_force"] = "gtc"
    if take is not None:
        order["take_profit"] = {"limit_price": take}
    if stop is not None:
        order["stop_loss"] = {"stop_price": stop}
    return order


def _exit_prices(strategy: Strategy, price: float, direction: int) -> tuple[str | None, str | None]:
    """The prices of the stop loss and the take profit."""

    def at(distance: float | None, sign: int) -> str | None:
        if not distance:
            return None
        move = price * distance / 100 if strategy.sl_tp_is_percent is not False else distance
        level = price + sign * move
        if level <= 0:
            raise BrokerError(400, "the stop loss or take profit is further than the price itself.")
        return f"{level:.{2 if level >= 1 else 4}f}"

    return at(strategy.stop_loss, -direction), at(strategy.take_profit, direction)


def _number(value: float) -> str:
    return f"{value:.9f}".rstrip("0").rstrip(".")


# --- the signal log ----------------------------------------------------------------------


def _last(strategy: Strategy, ticker: str, db: Session) -> SignalLog | None:
    return (
        db.query(SignalLog)
        .filter_by(strategy_id=strategy.id, ticker=ticker)
        .order_by(SignalLog.created_at.desc(), SignalLog.id.desc())
        .first()
    )


def _bar(entry: SignalLog) -> str:
    return (entry.debug_data or {}).get("Bar", "")


def _is_news(signal: Signal, last: SignalLog | None) -> bool:
    """Whether the signal began after the last recorded one: it is told once, not every bar."""
    return last is None or last.action != signal.action or _bar(last) < signal.since


def _was_answered(signal: Signal, last: SignalLog | None, db: Session) -> bool:
    """Whether this bar already led to an order or a refusal (one that got lost is retried)."""
    if last is None or last.action != signal.action or _bar(last) != signal.bar:
        return False
    return db.query(TradeLog).filter_by(signal_id=last.id, status="lost").first() is None


def _record(
    strategy: Strategy, ticker: str, signal: Signal, price: float, result: str | None, db: Session
) -> SignalLog:
    entry = SignalLog(
        user_id=strategy.user_id,
        strategy_id=strategy.id,
        ticker=ticker,
        action=signal.action,
        price=price,
        debug_data={"Bar": signal.bar, **signal.values},
        executed=False,
        result=result,
    )
    db.add(entry)
    db.commit()
    return entry


def _why_nothing(signal: Signal, position: Position) -> str:
    if signal.action == "sell":
        return "Already sold short." if position.quantity < 0 else "There is nothing to sell."
    if position.quantity > 0:
        return f"Already holds {_shares(position.quantity)}."
    return "Waits for a sell signal after its last exit."


def _shares(quantity: float) -> str:
    text = _number(round(abs(quantity), 4))
    return f"{text} {'share' if text == '1' else 'shares'}"


def _sent(order: dict[str, Any]) -> str:
    size = f"${order['notional']}" if "notional" in order else _shares(float(order["qty"]))
    return f"Order sent: {order['side']} {size}."


def _tell(
    strategy: Strategy, ticker: str, action: str, price: float, result: str | None, db: Session
) -> None:
    preferences = preferences_of(strategy.user_id, db)
    if preferences.email_alerts_enabled and preferences.notify_on_signal:
        send_signal_notification(strategy.user.email, ticker, action, price, strategy.title, result)


__all__ = ["SIGNAL", "check_and_run_strategies", "check_strategy", "is_due"]

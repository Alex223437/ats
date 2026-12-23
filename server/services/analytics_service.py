"""What the strategies earned, in dollars, from the fills of their own orders.

A result exists once a position is closed; what is still held does not count yet. Orders
placed by hand belong to no strategy and are not here.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

import pandas as pd
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from lab import metrics
from models import TradeLog
from services.orders import STOP_LOSS, TAKE_PROFIT

TRADING_DAYS = 252
# Fewer days say nothing about the ratio of a year.
MIN_SHARPE_DAYS = 20
MAX_ORDERS = 300


def _midnight(day: dt.date) -> dt.datetime:
    return dt.datetime.combine(day, dt.time())


def analyse(
    user_id: int,
    db: Session,
    strategy_id: int | None = None,
    ticker: str | None = None,
    start: dt.date | None = None,
    end: dt.date | None = None,
) -> dict[str, Any]:
    """Results and orders of the strategies of a user; ``end`` is a day that still counts."""
    query = db.query(TradeLog).filter_by(user_id=user_id).options(joinedload(TradeLog.strategy))
    if strategy_id is not None:
        query = query.filter(TradeLog.strategy_id == strategy_id)
    if ticker:
        query = query.filter(TradeLog.symbol == ticker)
    # An order belongs to the day it was filled, until then to the day it was sent.
    time = TradeLog.filled_at
    if start is not None:
        first = _midnight(start)
        query = query.filter(or_(time >= first, time.is_(None) & (TradeLog.timestamp >= first)))
    if end is not None:
        after = _midnight(end + dt.timedelta(days=1))
        query = query.filter(or_(time < after, time.is_(None) & (TradeLog.timestamp < after)))
    orders = sorted(query.all(), key=lambda t: (t.filled_at or t.timestamp, t.id))

    closed = [order for order in orders if order.pnl is not None]
    curve = _curve(closed)
    return {
        "summary": _summary(closed, curve, end),
        "by_ticker": _totals((order.symbol, order.symbol, order.pnl) for order in closed),
        "by_strategy": _totals(
            (order.strategy_id, order.strategy.title, order.pnl) for order in closed
        ),
        "curve": [{"date": day.isoformat(), "pnl": total} for day, total in curve],
        "orders": [_order(order) for order in reversed(orders) if not _is_noise(order)][
            :MAX_ORDERS
        ],
    }


def _curve(closed: list[TradeLog]) -> list[tuple[dt.date, float]]:
    """The running total after every day with a result."""
    total, by_day = 0.0, {}
    for order in closed:
        total = round(total + order.pnl, 2)
        by_day[order.filled_at.date()] = total
    return list(by_day.items())


def _summary(
    closed: list[TradeLog], curve: list[tuple[dt.date, float]], end: dt.date | None
) -> dict[str, float | int | None]:
    if not closed:
        # Unknown, not zero.
        return {
            "trades": 0,
            "total": None,
            "win_rate": None,
            "average": None,
            "max_drawdown": None,
            "sharpe": None,
        }
    total = curve[-1][1]
    peak = drawdown = 0.0
    for _, value in curve:
        peak = max(peak, value)
        drawdown = max(drawdown, peak - value)
    return {
        "trades": len(closed),
        "total": total,
        "win_rate": round(100 * sum(order.pnl > 0 for order in closed) / len(closed), 1),
        "average": round(total / len(closed), 2),
        "max_drawdown": round(drawdown, 2),
        "sharpe": _sharpe(curve, end or dt.datetime.now(dt.timezone.utc).date()),
    }


def _sharpe(curve: list[tuple[dt.date, float]], end: dt.date) -> float | None:
    """Of the daily results, days without one included; the size of the account cancels out."""
    totals = pd.Series({pd.Timestamp(day): value for day, value in curve})
    days = pd.bdate_range(totals.index[0], max(pd.Timestamp(end), totals.index[-1]))
    daily = totals.reindex(days.union(totals.index)).ffill().diff().fillna(totals.iloc[0])
    if len(daily) < MIN_SHARPE_DAYS or not daily.std():
        return None
    return round(float(metrics.sharpe_ratio(daily, TRADING_DAYS)), 2)


def _totals(rows: Iterable[tuple[Any, str, float]]) -> list[dict[str, Any]]:
    """The result per key, the best first."""
    totals, names = defaultdict(float), {}
    for key, name, pnl in rows:
        totals[key] += pnl
        names[key] = name
    ranked = sorted(totals.items(), key=lambda item: -item[1])
    return [{"key": key, "name": names[key], "pnl": round(pnl, 2)} for key, pnl in ranked]


def _is_noise(order: TradeLog) -> bool:
    """A stop loss or take profit that ended unused because the position was closed."""
    ended = order.status in ("canceled", "expired", "replaced") and not order.filled_quantity
    return ended and order.reason in (STOP_LOSS, TAKE_PROFIT)


def _order(order: TradeLog) -> dict[str, Any]:
    return {
        "id": order.id,
        "time": order.filled_at or order.timestamp,
        "symbol": order.symbol,
        "action": order.action,
        "reason": order.reason,
        "quantity": order.filled_quantity or order.quantity,
        "price": order.price,
        "status": order.status,
        "pnl": order.pnl,
        "strategy": order.strategy.title,
    }

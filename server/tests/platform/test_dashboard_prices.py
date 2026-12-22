"""Prices of the dashboard: one year of daily bars and the signals the strategies recorded."""

from __future__ import annotations

import asyncio
import json
from datetime import date, datetime, timedelta

import pandas as pd
import pytest


def bars(days=260):
    index = pd.bdate_range(end="2026-12-22", periods=days, name="Date")
    close = pd.Series(range(100, 100 + days), index=index, dtype=float)
    return pd.DataFrame({"Close": close, "RSI_14": 55.5, "EMA_10": close - 2})


@pytest.fixture
def account(db):
    """A user who watches SPY with a running strategy and AAPL without one."""
    from models import Strategy, StrategyTicker, User, UserStock

    user = User(username="tester", email="tester@example.com", password="x")
    user.stocks = [UserStock(ticker="SPY"), UserStock(ticker="AAPL")]
    strategy = Strategy(user=user, title="RSI on SPY", is_enabled=True)
    db.add_all([user, strategy])
    db.flush()
    db.add(StrategyTicker(strategy_id=strategy.id, user_stock_id=user.stocks[0].id))
    db.commit()
    return user, strategy


@pytest.fixture
def downloads(monkeypatch, account):
    """What the dashboard asks the price provider for."""
    from data.market_data import MarketData

    calls = []

    def download(ticker, multiplier=1, timespan="hour", from_date=None, to_date=None, **_):
        calls.append((ticker, multiplier, timespan, from_date))
        return bars()

    monkeypatch.setattr(MarketData, "download_data", staticmethod(download))
    return calls


def test_the_chart_and_the_overview_read_the_same_year_of_daily_bars(db, account, downloads):
    from routes.stock import get_stock_data, get_stock_overview

    user, _ = account
    answer = asyncio.run(get_stock_data("SPY", strategy_id=None, raw=True))
    rows = json.loads(answer.body)["data"]
    assert len(rows) == 260
    assert rows[-1] == {"Date": "2026-12-22", "Close": 359.0}

    overview = get_stock_overview(db, user)
    assert [row["symbol"] for row in overview] == ["SPY", "AAPL"]
    assert overview[0]["price"] == rows[-1]["Close"]

    start = str(date.today() - timedelta(days=370))
    assert downloads == [(t, 1, "day", start) for t in ("SPY", "SPY", "AAPL")]


def test_the_signal_is_the_last_one_the_running_strategy_recorded(db, account, downloads):
    from models import SignalLog
    from routes.stock import get_stock_overview

    user, strategy = account
    assert [row["signal"] for row in get_stock_overview(db, user)] == [None, None]

    for day, action in ((20, "sell"), (22, "buy"), (21, "hold")):
        db.add(
            SignalLog(
                user_id=user.id,
                strategy_id=strategy.id,
                ticker="SPY",
                action=action,
                price=1.0,
                created_at=datetime(2026, 12, day),
            )
        )
    db.commit()
    spy, aapl = get_stock_overview(db, user)
    assert (spy["signal"], spy["strategy"]) == ("BUY", "RSI on SPY")
    assert (aapl["signal"], aapl["strategy"]) == (None, None)


def test_hourly_and_daily_bars_of_one_period_are_cached_apart(monkeypatch):
    from data import market_data

    def answer(url, params):
        size = 2 if "/day/" in url else 3

        class Response:
            raise_for_status = staticmethod(lambda: None)

            @staticmethod
            def json():
                bar = {"o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "v": 10}
                return {"results": [{**bar, "t": 1_766_000_000_000 + i} for i in range(size)]}

        return Response

    monkeypatch.setattr(market_data.requests, "get", answer)
    monkeypatch.setattr(market_data, "_data_cache", {})
    period = {"from_date": "2026-01-01", "to_date": "2026-12-22"}
    assert len(market_data.MarketData.download_data("SPY", 1, "day", **period)) == 2
    assert len(market_data.MarketData.download_data("SPY", 1, "hour", **period)) == 3

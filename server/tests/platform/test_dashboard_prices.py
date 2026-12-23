"""Prices of the dashboard, the signals the strategies recorded, and the watchlist."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import pytest


@pytest.fixture
def market(monkeypatch):
    """Daily bars of the data service; ``failing`` tickers get no answer."""
    pytest.importorskip("fastapi")
    from lab.data import AlpacaError
    from services import prices

    class Market:
        requests: list = []
        failing: set = set()
        last = 359.0

        def get_bars(self, request):
            Market.requests.append(request)
            if request.symbol in Market.failing:
                raise AlpacaError("HTTP 429")
            index = pd.bdate_range(end="2026-12-22", periods=260, tz="UTC")
            return pd.DataFrame({"close": Market.last - 259 + pd.Series(range(260), index)})

    Market.requests, Market.failing = [], set()
    monkeypatch.setattr(prices, "AlpacaBarSource", Market)
    monkeypatch.setattr(prices, "_loaded", {})
    return Market


@pytest.fixture
def client(sign_up, market):
    client = sign_up("ann")
    for ticker in ("spy", "AAPL"):
        assert client.post("/users/me/stocks/add", params={"ticker": ticker}).status_code == 200
    return client


@pytest.fixture
def strategy(client, db):
    """A running strategy on SPY."""
    from models import Strategy, StrategyTicker, UserStock

    spy = db.query(UserStock).filter_by(ticker="SPY").one()
    strategy = Strategy(user_id=spy.user_id, title="RSI on SPY", is_enabled=True)
    strategy.tickers = [StrategyTicker(user_stock=spy)]
    db.add(strategy)
    db.commit()
    return strategy


def test_the_chart_and_the_overview_read_the_same_prices_once(client, market):
    bars = client.get("/api/data/SPY").json()["data"]
    assert len(bars) == 260
    assert bars[-1] == {"Date": "2026-12-22", "Close": 359.0}

    spy, aapl = client.get("/stocks/overview").json()
    assert (spy["symbol"], spy["price"]) == ("SPY", 359.0)
    assert spy["rsi"] == 100.0  # it only went up
    assert aapl["symbol"] == "AAPL"
    assert sorted(r.symbol for r in market.requests) == ["AAPL", "SPY"]


def test_a_ticker_without_prices_stays_in_the_overview(client, market):
    market.failing = {"AAPL"}
    spy, aapl = client.get("/stocks/overview").json()
    assert spy["price"] == 359.0
    assert (aapl["symbol"], aapl["price"], aapl["rsi"]) == ("AAPL", None, None)

    answer = client.get("/api/data/AAPL")
    assert (answer.status_code, answer.json()["detail"]) == (
        503,
        "There are no prices of AAPL right now",
    )


def test_prices_are_renewed_and_the_older_ones_bridge_an_outage(client, market, monkeypatch):
    from services import prices

    assert client.get("/stocks/overview").json()[0]["price"] == 359.0
    clock = prices.time.monotonic()
    monkeypatch.setattr(prices.time, "monotonic", lambda: clock + prices.FRESH_SECONDS + 1)

    market.failing = {"SPY"}
    assert client.get("/stocks/overview").json()[0]["price"] == 359.0
    market.failing, market.last = set(), 360.0
    assert client.get("/stocks/overview").json()[0]["price"] == 360.0


def test_the_signal_is_the_last_one_the_running_strategy_recorded(client, db, strategy):
    from models import SignalLog

    assert [row["signal"] for row in client.get("/stocks/overview").json()] == [None, None]

    for day, action in ((20, "sell"), (22, "buy"), (21, "hold")):
        db.add(
            SignalLog(
                user_id=strategy.user_id,
                strategy_id=strategy.id,
                ticker="SPY",
                action=action,
                price=1.0,
                created_at=datetime(2026, 12, day),
            )
        )
    db.commit()
    spy, aapl = client.get("/stocks/overview").json()
    assert (spy["signal"], spy["strategy"]) == ("BUY", "RSI on SPY")
    assert (aapl["signal"], aapl["strategy"]) == (None, None)


def test_a_ticker_of_a_running_strategy_cannot_be_removed(client, db, strategy):
    """The strategy would never sell what it holds."""
    from models import StrategyTicker

    def remove():
        return client.delete("/users/me/stocks/remove", params={"ticker": "SPY"})

    answer = remove()
    assert (answer.status_code, answer.json()["detail"]) == (
        400,
        "SPY is traded by the running strategy RSI on SPY, stop it first",
    )

    strategy.is_enabled = False
    db.commit()
    assert remove().status_code == 200
    # No link with an empty ticker stays behind, those stopped the whole automation.
    assert db.query(StrategyTicker).count() == 0
    assert client.get("/users/me/stocks/").json() == {"stocks": ["AAPL"]}


def test_the_watchlist_takes_tickers_only(client):
    def add(ticker):
        return client.post("/users/me/stocks/add", params={"ticker": ticker})

    assert add("BRK.B").status_code == 200
    assert (add("spy").status_code, add("spy").json()["detail"]) == (
        400,
        "SPY is already in your watchlist",
    )
    for wrong in ("", "../account", "A" * 13, "SPY?x=1"):
        assert add(wrong).status_code == 422

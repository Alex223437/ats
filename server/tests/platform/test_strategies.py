"""Saving, starting and changing strategies, and the results page."""

from __future__ import annotations

import datetime as dt
import json

import pytest

RULES = {
    "strategy_type": "custom",
    "title": "RSI",
    "buy_signals": [{"indicator": "RSI", "operator": "<", "value": 30}],
    "sell_signals": [],
    "signal_logic": "AND",
    "confirmation_candles": 1,
    "default_timeframe": "1H",
    "market_check_frequency": "1 Hour",
    "automation_mode": "NotifyOnly",
    "trade_amount": 100,
    "use_notional": True,
}
NETWORK = {
    "strategy_type": "ml_tf",
    "title": "Network",
    "training_ticker": "SPY",
    "training_from_date": "2024-01-01",
    "training_to_date": "2025-12-31",
    "automation_mode": "NotifyOnly",
    "trade_amount": 3,
}


@pytest.fixture
def client(sign_up, monkeypatch, tmp_path):
    from services import network

    monkeypatch.setattr(network, "NETWORKS_DIR", tmp_path / "networks")
    client = sign_up("ann")
    for ticker in ("SPY", "AAPL", "QQQ"):
        client.post("/users/me/stocks/add", params={"ticker": ticker})
    return client


def create(client, base=RULES, **settings):
    return client.post("/strategies", json={**base, **settings})


def link(client, id, *tickers):
    return client.post(f"/strategies/{id}/tickers", json={"tickers": list(tickers)})


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"trade_amount": 0}, "greater than 0"),
        ({"trade_amount": -5}, "greater than 0"),
        ({"trade_amount": 0.5}, "orders from $1"),
        ({"trade_amount": 150, "use_notional": False, "use_balance_percent": True}, "at most 100"),
        ({"use_balance_percent": True, "trade_amount": 10}, "either in dollars or in percent"),
        ({"stop_loss": 5}, "whole shares"),
        ({"use_notional": False, "trade_amount": 1.5, "take_profit": 5}, "whole shares"),
        ({"use_notional": False, "trade_amount": 1, "stop_loss": 100}, "never sells"),
        ({"allow_short": True}, "Only whole shares can be sold short"),
        ({"confirmation_candles": -3}, "greater than or equal to 1"),
        ({"title": "   "}, "at least 1 character"),
        ({"market_check_frequency": "2 Hours"}, "Input should be"),
    ],
)
def test_settings_that_cannot_work_are_refused_when_saved(client, settings, message):
    """They used to be saved and then failed at every signal."""
    answer = create(client, **settings)
    assert answer.status_code == 422
    assert message in answer.text


def test_a_strategy_is_saved_and_changed_only_while_it_stands_still(client):
    id = create(client).json()["id"]
    assert client.put(f"/strategies/{id}/enable").json()["detail"] == (
        "Pick a ticker and save before starting"
    )
    assert link(client, id, "SPY", "SPY", "AAPL").status_code == 200
    assert client.put(f"/strategies/{id}/enable").status_code == 200

    for answer in (
        client.put(f"/strategies/{id}", json=RULES),
        link(client, id, "QQQ"),
        client.delete(f"/strategies/{id}"),
    ):
        assert (answer.status_code, answer.json()["detail"]) == (
            400,
            "Stop the strategy to change it",
        )

    client.put(f"/strategies/{id}/disable")
    changed = client.put(f"/strategies/{id}", json={**RULES, "title": "New", "trade_amount": 50})
    assert (changed.json()["title"], changed.json()["trade_amount"]) == ("New", 50)
    assert changed.json()["tickers"] == ["SPY", "AAPL"]
    assert client.delete(f"/strategies/{id}").status_code == 200
    assert client.get("/strategies").json() == []


def test_a_kept_ticker_keeps_its_place_in_the_trade(client, db):
    from models import StrategyTicker

    id = create(client).json()["id"]
    link(client, id, "SPY", "AAPL")
    db.query(StrategyTicker).update({"target": 1})
    db.commit()
    link(client, id, "QQQ", "SPY")
    db.expire_all()
    links = {x.user_stock.ticker: x.target for x in db.query(StrategyTicker)}
    assert links == {"SPY": 1, "QQQ": 0}
    answer = link(client, id, "TSLA")
    assert answer.json()["detail"] == "Not in your watchlist: TSLA"


def test_strategies_belong_to_their_owner(client, sign_up):
    id = create(client).json()["id"]
    other = sign_up("bob")
    path = f"/strategies/{id}"
    for answer in (
        other.put(path, json=RULES),
        other.put(f"{path}/enable"),
        other.get(f"{path}/logs"),
        other.delete(path),
    ):
        assert answer.status_code == 404


def test_the_log_has_bounds(client):
    id = create(client).json()["id"]
    assert client.get(f"/strategies/{id}/logs").json() == []
    assert client.get(f"/strategies/{id}/logs", params={"limit": -1}).status_code == 422


# --- networks -----------------------------------------------------------------------------


def trained(id):
    from services import network

    folder = network.folder(id)
    folder.mkdir(parents=True)
    (folder / network.SCALING).write_text(json.dumps({}))


def test_a_network_belongs_to_one_strategy_and_its_settings(client, monkeypatch):
    """Two networks on one ticker used to share a file: training one replaced the other."""
    from services import network

    first, second = (create(client, NETWORK).json()["id"] for _ in range(2))
    link(client, first, "SPY")
    assert client.put(f"/strategies/{first}/enable").json()["detail"] == (
        "Train the network before starting"
    )
    monkeypatch.setattr(network, "training_bars", lambda *period: period)
    monkeypatch.setattr(network, "train", lambda id, bars: trained(id))
    for id in (first, second):
        assert client.post(f"/strategies/{id}/train").status_code == 200
    strategy = client.get("/strategies").json()[0]
    assert strategy["last_trained_at"] is not None

    client.put(f"/strategies/{first}", json={**NETWORK, "title": "Another name"})
    assert network.exists(first)
    client.put(f"/strategies/{first}", json={**NETWORK, "training_from_date": "2023-01-01"})
    assert not network.exists(first)  # it learned another period
    assert client.get("/strategies").json()[0]["last_trained_at"] is None
    assert network.exists(second)
    client.delete(f"/strategies/{second}")
    assert not network.exists(second)


def test_a_network_trades_only_the_ticker_it_knows(client):
    id = create(client, NETWORK).json()["id"]
    answer = link(client, id, "AAPL")
    assert answer.json()["detail"] == "A network trades only the ticker it was trained on"
    assert create(client, NETWORK, training_from_date="").status_code == 422
    answer = create(client, NETWORK, training_to_date="2023-12-31")
    assert "has to start before it ends" in answer.text


def test_why_a_training_failed(client, monkeypatch):
    from lab.data import AlpacaError
    from services import network

    id = create(client, NETWORK).json()["id"]

    def no_answer(*period):
        raise AlpacaError("HTTP 500")

    def too_short(*period):
        raise network.NetworkError("The period has only 12 hourly bars, the network needs 500.")

    monkeypatch.setattr(network, "training_bars", no_answer)
    assert client.post(f"/strategies/{id}/train").status_code == 502
    monkeypatch.setattr(network, "training_bars", too_short)
    answer = client.post(f"/strategies/{id}/train")
    assert (answer.status_code, "only 12 hourly bars" in answer.text) == (400, True)
    rules = create(client).json()["id"]
    assert client.post(f"/strategies/{rules}/train").status_code == 400


# --- the results page -----------------------------------------------------------------------


@pytest.fixture
def results(client, db):
    """A month of closed trades: a dollar more every day on SPY, one bad day on QQQ."""
    from models import Strategy, TradeLog

    ids = [create(client, title=title).json()["id"] for title in ("Good", "Bad")]
    user_id = db.get(Strategy, ids[0]).user_id

    def fill(day, id, symbol, action, price, shares, status="filled"):
        at = dt.datetime(2026, 11, day, 15)
        filled = shares if status == "filled" else 0
        db.add(
            TradeLog(
                user_id=user_id,
                strategy_id=id,
                symbol=symbol,
                action=action,
                price=price,
                quantity=shares,
                filled_quantity=filled,
                filled_at=at if filled else None,
                timestamp=at,
                status=status,
            )
        )

    for day in range(2, 28):
        fill(day, ids[0], "SPY", "buy", 100, 1)
        fill(day, ids[0], "SPY", "sell", 101 + day % 3, 1)
    fill(27, ids[1], "QQQ", "buy", 50, 10)
    fill(27, ids[1], "QQQ", "sell", 41, 10)
    fill(28, ids[1], "QQQ", "buy", 50, 10, status="rejected")
    db.flush()
    from services.orders import settle, trades_of

    for id, symbol in zip(ids, ("SPY", "QQQ"), strict=True):
        settle(trades_of(id, symbol, db))
    db.commit()
    return ids


def test_results_are_in_dollars_and_show_the_losers_too(client, results):
    answer = client.get("/analytics", params={"end_date": "2026-11-30"}).json()
    summary = answer["summary"]
    assert (summary["trades"], summary["total"]) == (27, 52 - 90)
    assert summary["win_rate"] == pytest.approx(100 * 26 / 27, abs=0.1)
    assert summary["average"] == pytest.approx(-38 / 27, abs=0.01)
    assert summary["max_drawdown"] == 90 - 1
    assert summary["sharpe"] < 0
    assert [(row["name"], row["pnl"]) for row in answer["by_ticker"]] == [("SPY", 52), ("QQQ", -90)]
    assert [row["name"] for row in answer["by_strategy"]] == ["Good", "Bad"]
    assert answer["curve"][-1] == {"date": "2026-11-27", "pnl": -38}
    assert answer["orders"][0]["status"] == "rejected"


def test_filters_include_both_days(client, results):
    """The last day of a period used to be left out."""

    def summary(**params):
        return client.get("/analytics", params=params).json()["summary"]

    assert summary(start_date="2026-11-27", end_date="2026-11-27")["total"] == 1 - 90
    assert summary(start_date="2026-11-27", end_date="2026-11-27", ticker="SPY")["total"] == 1
    assert summary(strategy_id=results[1])["total"] == -90
    few = summary(start_date="2026-11-02", end_date="2026-11-06")
    assert (few["trades"], few["sharpe"]) == (5, None)  # too few days for a ratio


def test_without_a_closed_trade_nothing_is_known(client, sign_up, results):
    summary = sign_up("bob").get("/analytics").json()["summary"]
    assert summary.pop("trades") == 0
    assert set(summary.values()) == {None}

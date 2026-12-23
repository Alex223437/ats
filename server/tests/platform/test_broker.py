"""Connecting an Alpaca account, and what the Trading page does with it."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from fake_alpaca import KEYS

PAPER = "https://paper-api.alpaca.markets"


def connect(client, keys=KEYS, address=PAPER):
    body = {"broker": "alpaca", "api_key": keys[0], "api_secret": keys[1], "base_url": address}
    return client.post("/user/brokers", json=body)


def check(client):
    return client.get("/user/brokers/alpaca/check").json()


@pytest.fixture
def client(sign_up, alpaca):
    client = sign_up("ann")
    assert connect(client).status_code == 200
    return client


def test_the_answers_never_contain_the_keys(client):
    for answer in (connect(client), client.get("/user/brokers")):
        assert KEYS[0] not in answer.text and KEYS[1] not in answer.text


def test_keys_that_do_not_work_are_not_stored(sign_up, alpaca, db):
    client = sign_up("ann")
    answer = connect(client, ("PK-WRONG", "secret"))
    assert (answer.status_code, answer.json()["detail"]) == (
        400,
        "Alpaca does not accept these keys.",
    )
    alpaca.down = True
    answer = connect(client)
    assert answer.status_code == 502
    assert "did not answer" in answer.json()["detail"]
    assert client.get("/user/brokers").json() == []


def test_new_keys_replace_the_old_ones(client, alpaca, db):
    """It used to answer "Broker already connected", with no way out in the interface."""
    alpaca.keys = {("PK-NEW", "new secret")}
    assert check(client) == {"connected": False, "error": "Alpaca does not accept these keys."}

    assert connect(client, ("PK-NEW", "new secret")).status_code == 200
    assert check(client)["connected"] is True
    assert db.execute(text("select count(*) from user_brokers")).scalar() == 1


@pytest.mark.parametrize(
    ("address", "paper"),
    [
        ("https://paper-api.alpaca.markets/v2", True),
        ("paper-api.alpaca.markets", True),
        ("https://api.alpaca.markets/", False),
    ],
)
def test_the_page_knows_a_live_account_from_a_paper_one(client, address, paper):
    assert connect(client, address=address).status_code == 200
    assert check(client)["paper"] is paper


@pytest.mark.parametrize(
    "address",
    [
        "http://169.254.169.254/latest/meta-data",
        "http://db:5432",
        "https://paper-api.alpaca.markets.example.com",
        "https://paper-api.alpaca.markets@example.com",
        "",
    ],
)
def test_the_server_sends_requests_to_alpaca_only(client, alpaca, address):
    alpaca.requests.clear()
    answer = connect(client, address=address)
    assert answer.status_code == 422
    assert "paper-api.alpaca.markets" in answer.text
    assert alpaca.requests == []


def test_the_total_profit_counts_what_is_held(client, alpaca):
    """Fills alone made every open position a loss: 100 shares at $100 were −$10,000."""
    buy(client, qty=100)
    alpaca.trade("SPY", 100.0)
    alpaca.prices["SPY"] = 105.0
    assert check(client)["total_pnl"] == 500.0

    buy(client, notional=100)
    alpaca.trade("SPY", 110.0)  # a fraction of a share
    assert check(client)["total_pnl"] == 1000.0
    assert check(client)["today_pnl"] == 1000.0


def test_a_long_history_of_fills_is_read_page_by_page(client, alpaca):
    for _ in range(150):
        buy(client, qty=1)
        alpaca.trade("SPY", 10.0)
    alpaca.prices["SPY"] = 11.0
    assert check(client)["total_pnl"] == 150.0


def test_disconnecting_removes_the_keys(client, db):
    assert client.delete("/user/brokers/alpaca").status_code == 200
    assert db.execute(text("select count(*) from user_brokers")).scalar() == 0
    answer = client.get("/orders")
    assert (answer.status_code, answer.json()["detail"]) == (404, "Alpaca is not connected")


# --- the Trading page ---------------------------------------------------------------------


def buy(client, **order):
    body = {"symbol": "spy", "side": "buy", "order_type": "market", "time_in_force": "day"}
    return client.post("/orders", json={**body, **order})


def test_a_filled_order_stays_in_the_list_with_its_price(client, alpaca):
    """Only open orders were listed: a market order was gone before the page showed it."""
    sent = buy(client, notional=250).json()
    assert (sent["status"], sent["qty"], sent["notional"]) == ("accepted", None, 250)

    alpaca.trade("SPY", 500.0)
    (order,) = client.get("/orders").json()
    assert (order["status"], order["filled_qty"], order["filled_avg_price"]) == ("filled", 0.5, 500)
    assert client.get("/trades").json()[0]["qty"] == 0.5


def test_a_refused_order_says_why(client, alpaca):
    alpaca.refusal = "insufficient buying power"
    answer = buy(client, qty=1)
    assert (answer.status_code, answer.json()["detail"]) == (
        400,
        "Alpaca: insufficient buying power",
    )


def test_what_did_not_happen_is_not_reported_as_done(client, alpaca):
    order = buy(client, qty=1).json()
    alpaca.trade("SPY", 100.0)
    answer = client.delete(f"/orders/{order['id']}")
    assert (answer.status_code, answer.json()["detail"]) == (
        400,
        "Alpaca: order is not cancelable",
    )
    assert client.delete("/trades/AAPL").status_code == 400
    assert client.delete("/trades/SPY").json()["side"] == "sell"

    waiting = buy(client, qty=1).json()
    assert client.delete(f"/orders/{waiting['id']}").status_code == 200


@pytest.mark.parametrize(
    ("order", "message"),
    [
        ({}, "either a number of shares or an amount"),
        ({"qty": 1, "notional": 100}, "either a number of shares or an amount"),
        ({"qty": -1}, "greater than 0"),
        ({"notional": 100, "time_in_force": "gtc"}, "trades at market"),
        ({"qty": 1, "order_type": "limit"}, "Enter the limit price"),
        ({"qty": 1, "order_type": "stop_limit", "limit_price": 10}, "Enter the stop price"),
        ({"qty": 1, "order_type": "trailing_stop"}, "distance of the stop"),
        ({"qty": 1, "symbol": "../account"}, "String should match pattern"),
    ],
)
def test_an_order_that_makes_no_sense_never_reaches_the_broker(client, alpaca, order, message):
    alpaca.requests.clear()
    answer = buy(client, **order)
    assert answer.status_code == 422
    assert message in answer.text
    assert alpaca.requests == []

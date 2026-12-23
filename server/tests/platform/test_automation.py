"""The automation from prices to orders: a real account of the platform, Alpaca in memory."""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from fake_alpaca import KEYS

RULES = {
    "strategy_type": "custom",
    "title": "RSI",
    "buy_signals": [{"indicator": "RSI", "operator": "<", "value": 30}],
    "sell_signals": [{"indicator": "RSI", "operator": ">", "value": 70}],
    "signal_logic": "AND",
    "confirmation_candles": 1,
    "default_timeframe": "1H",
    "market_check_frequency": "1 Hour",
    "automation_mode": "FullAuto",
    "trade_amount": 100,
    "use_notional": True,
}
SHARES = {"trade_amount": 4, "use_notional": False}


class Market:
    """Hourly bars of every ticker up to the clock; the last one is still running."""

    def __init__(self):
        self.now = pd.Timestamp("2026-12-21T12:10Z")
        self.closes = {}
        self.running = {}  # the price of the running bar, if it differs from the last one
        self.failing = set()

    def of(self, symbol):
        wave = 100 + np.sin(np.arange(200))  # RSI around 50
        return self.closes.setdefault(symbol, list(wave))

    def price(self, symbol="SPY"):
        return self.running.get(symbol, self.of(symbol)[-1])

    def hours(self, changes, symbol="SPY"):
        """Let as many hours pass, each with a change of the price in percent."""
        for change in changes:
            for other in {symbol, *self.closes}:
                step = change if other == symbol else 0
                self.of(other).append(self.of(other)[-1] * (1 + step / 100))
            self.now += pd.Timedelta(hours=1)
        self.running.clear()

    def fall(self, symbol="SPY"):
        self.hours([-1] * 24, symbol)  # RSI below 30, also after a rise

    def rise(self, symbol="SPY"):
        self.hours([1.2] * 24, symbol)  # and above 70

    def get_bars(self, request):
        from lab.data import AlpacaError

        if request.symbol in self.failing:
            raise AlpacaError("HTTP 500")
        closes = [*self.of(request.symbol), self.price(request.symbol)]
        index = pd.date_range(end=self.now.floor("h"), periods=len(closes), freq="h")
        close = pd.Series(closes, index)
        return pd.DataFrame({"open": close, "high": close, "low": close, "close": close})


@pytest.fixture
def market(monkeypatch, alpaca, make_session):
    """The clock and the prices; ``check()`` is one tick of the scheduler."""
    from services import automation_service, orders, signals

    market = Market()

    def utcnow():
        return market.now.tz_localize(None).to_pydatetime()

    monkeypatch.setattr(signals, "AlpacaBarSource", lambda: market)
    monkeypatch.setattr(automation_service, "SessionLocal", make_session)
    monkeypatch.setattr(automation_service, "_now", lambda: market.now)
    monkeypatch.setattr(automation_service, "utcnow", utcnow)
    monkeypatch.setattr(orders, "utcnow", utcnow)
    monkeypatch.setattr(orders.time, "sleep", lambda seconds: None)
    alpaca.clock = lambda: market.now.to_pydatetime()
    market.check = automation_service.check_and_run_strategies

    def trade(symbol="SPY"):
        """The exchange fills what waits, a minute later the platform looks again."""
        alpaca.trade(symbol, market.price(symbol))
        market.now += pd.Timedelta(minutes=1)
        market.check()

    market.trade = trade
    return market


@pytest.fixture
def emails(monkeypatch):
    from services import email_service

    sent = []
    monkeypatch.setattr(
        email_service, "send_email_notification", lambda to, subject, body: sent.append(subject)
    )
    return sent


@pytest.fixture
def start(sign_up, market):
    """A user with a running strategy; the client answers for the strategy as the page does."""

    def _start(name="ann", tickers=("SPY",), broker=True, client=None, **settings):
        client = client or sign_up(name)
        if broker:
            keys = {"api_key": KEYS[0], "api_secret": KEYS[1]}
            body = {**keys, "base_url": "https://paper-api.alpaca.markets"}
            assert client.post("/user/brokers", json=body).status_code == 200
        for ticker in tickers:
            client.post("/users/me/stocks/add", params={"ticker": ticker})
        answer = client.post("/strategies", json={**RULES, **settings})
        assert answer.status_code == 200, answer.text
        client.id = answer.json()["id"]
        path = f"/strategies/{client.id}"
        client.post(f"{path}/tickers", json={"tickers": list(tickers)})
        answer = client.put(f"{path}/enable")
        assert answer.status_code == 200, answer.text
        return client

    return _start


def state(client):
    return next(s for s in client.get("/strategies").json() if s["id"] == client.id)


def log(client):
    """Action and result of the signals, the oldest first."""
    entries = client.get(f"/strategies/{client.id}/logs").json()
    return [(entry["action"], entry["result"]) for entry in reversed(entries)]


def sent(alpaca):
    """Side and size of our orders, the stop loss and take profit orders left out."""
    return [
        (o["side"], o["notional"] and f"${o['notional']}" or o["qty"])
        for o in alpaca.orders
        if not o["is_leg"]
    ]


# --- buying and selling -------------------------------------------------------------------


def test_a_strategy_sized_in_dollars_sells_what_it_bought(start, market, alpaca, emails):
    """Every sell of such a strategy used to be refused as a short sale: it never sold."""
    client = start()
    market.check()
    assert sent(alpaca) == []

    market.fall()
    market.check()
    assert sent(alpaca) == [("buy", "$100.00")]
    bought = market.price()
    market.trade()
    held = state(client)["holds"]["SPY"]
    assert held == pytest.approx(100 / bought)

    market.rise()
    market.check()
    assert sent(alpaca)[1:] == [("sell", f"{held:.9f}".rstrip("0"))]
    market.trade()
    assert alpaca.held == {}
    assert state(client)["holds"] == {}

    result = client.get("/analytics").json()
    earned = round(held * (market.price() - bought), 2)
    assert result["summary"]["total"] == earned > 0
    assert [(o["action"], o["status"], o["pnl"]) for o in result["orders"]] == [
        ("sell", "filled", earned),
        ("buy", "filled", None),
    ]
    assert [action for action, _ in log(client)] == ["buy", "sell"]
    assert emails == [
        "Trading signal: buy SPY",
        "Order filled: buy SPY",
        "Trading signal: sell SPY",
        "Order filled: sell SPY",
    ]


def test_percent_of_the_balance_are_dollars_not_shares(start, market, alpaca):
    """10 % of $100,000 used to order 10,000 shares, a million dollars at $100 a share."""
    start(trade_amount=10, use_notional=False, use_balance_percent=True)
    market.fall()
    market.check()
    assert sent(alpaca) == [("buy", "$10000.00")]


def test_a_signal_leads_to_one_order_however_long_it_lasts(start, market, alpaca):
    client = start(market_check_frequency="1 Minute")
    market.fall()
    for _ in range(3):
        market.check()  # not filled yet
        market.now += pd.Timedelta(minutes=1)
    market.trade()
    market.hours([-1, -1])
    market.check()
    assert sent(alpaca) == [("buy", "$100.00")]
    assert log(client) == [("buy", "Order sent: buy $100.00.")]


def test_the_running_bar_gives_no_signal(start, market, alpaca):
    start(market_check_frequency="1 Minute")
    market.hours([-1] * 3)
    market.running["SPY"] = market.price() * 0.7  # RSI far below 30 if the hour ended now
    market.check()
    assert sent(alpaca) == []


def test_shares_bought_by_hand_are_left_alone(start, market, alpaca):
    """A strategy without any used to sell from them, again on every check."""
    client = start(**SHARES)
    client.post(
        "/orders",
        json={
            "symbol": "SPY",
            "side": "buy",
            "order_type": "market",
            "time_in_force": "day",
            "qty": 50,
        },
    )
    market.trade()
    market.rise()
    market.check()
    assert log(client) == [("sell", "There is nothing to sell.")]

    market.fall()
    market.check()
    market.trade()
    assert alpaca.held["SPY"][0] == 54
    market.rise()
    market.check()
    market.trade()
    assert alpaca.held["SPY"][0] == 50


def test_two_strategies_on_one_ticker_keep_their_shares_apart(start, market, alpaca):
    first = start(**SHARES)
    second = start("bob", trade_amount=6, use_notional=False, sell_signals=[])
    market.fall()
    market.check()
    market.trade()
    assert (state(first)["holds"], state(second)["holds"]) == ({"SPY": 4}, {"SPY": 6})
    market.rise()
    market.check()
    market.trade()
    assert (state(first)["holds"], state(second)["holds"]) == ({}, {"SPY": 6})


def test_nothing_is_sold_short_unless_the_strategy_allows_it(start, market, alpaca):
    careful = start(**SHARES)
    market.rise()
    market.check()
    assert sent(alpaca) == []
    assert log(careful) == [("sell", "There is nothing to sell.")]

    bold = start("bob", **SHARES, allow_short=True)
    market.check()
    market.trade()
    assert state(bold)["holds"] == {"SPY": -4}
    sold = market.price()
    market.fall()
    market.check()
    market.trade()
    assert state(bold)["holds"] == {}
    assert bold.get("/analytics").json()["summary"]["total"] == pytest.approx(
        4 * (sold - market.price()), abs=0.01
    )


def test_a_short_sale_never_eats_shares_somebody_else_holds(start, market, alpaca):
    client = start(**SHARES, allow_short=True)
    alpaca.held["SPY"] = (10.0, 90.0)
    market.rise()
    market.check()
    assert sent(alpaca) == []
    assert "opposite position" in state(client)["last_error"]


@pytest.mark.parametrize("allow_short", [False, True])
def test_the_automation_holds_what_the_backtest_holds(start, market, alpaca, allow_short):
    """Five days hour by hour: the same position after every bar as in the backtest."""
    from services.backtest_engine import target_positions
    from services.rule_engine import apply_rules

    rules = {
        "buy_signals": [{"indicator": "RSI", "operator": "<", "value": 45}],
        "sell_signals": [{"indicator": "RSI", "operator": ">", "value": 55}],
    }
    start(**SHARES, **rules, allow_short=allow_short)
    first = len(market.of("SPY"))
    held = []
    for change in np.random.default_rng(5).normal(0, 0.8, 120):
        market.hours([change])
        market.check()
        alpaca.trade("SPY", market.price())
        held.append(alpaca.held.get("SPY", (0, 0))[0] / SHARES["trade_amount"])

    closes = pd.DataFrame({"Close": market.of("SPY")})
    signals = apply_rules(closes, rules["buy_signals"], rules["sell_signals"], "AND")
    signals.loc[: first - 1, ["Buy_Signal", "Sell_Signal"]] = False  # before it was started
    backtest = target_positions(signals["Buy_Signal"], signals["Sell_Signal"], allow_short)
    assert held == list(backtest[first:])
    assert set(held) == ({-1, 0, 1} if allow_short else {0, 1})


# --- stop loss and take profit ------------------------------------------------------------


@pytest.mark.parametrize(
    ("exits", "order_class", "types"),
    [
        ({"stop_loss": 5}, "oto", ["stop"]),
        ({"take_profit": 5}, "oto", ["limit"]),
        ({"stop_loss": 5, "take_profit": 10}, "bracket", ["limit", "stop"]),
    ],
)
def test_the_exits_wait_at_alpaca_until_canceled(
    start, market, alpaca, monkeypatch, exits, order_class, types
):
    """One without the other was refused, and both used to end with the first day."""
    orders = []
    submit = alpaca._submit
    monkeypatch.setattr(alpaca, "_submit", lambda o: orders.append(o) or submit(o))
    start(**SHARES, **exits)
    market.fall()
    market.check()
    assert orders[0]["order_class"] == order_class
    legs = [o for o in alpaca.orders if o["is_leg"]]
    assert [leg["type"] for leg in legs] == types
    assert {leg["time_in_force"] for leg in legs} == {"gtc"}
    for leg in legs:
        level = 1.05 if len(exits) == 1 else 1.10
        price = leg["limit_price"] or leg["stop_price"]
        expected = level if leg["type"] == "limit" else 0.95
        assert float(price) == pytest.approx(market.price() * expected, abs=0.01)


def test_after_a_stop_loss_the_strategy_waits_for_a_sell_signal(start, market, alpaca):
    client = start(**SHARES, stop_loss=5, take_profit=10)
    market.fall()
    market.check()
    market.trade()
    stop = next(o for o in alpaca.orders if o["type"] == "stop")
    market.hours([-6])
    alpaca.fill_leg(stop["id"], float(stop["stop_price"]))
    market.check()
    assert state(client)["holds"] == {}
    orders = client.get("/analytics").json()["orders"]
    # The take profit that was not needed is no trade.
    assert [(o["reason"], o["status"]) for o in orders] == [
        ("stop loss", "filled"),
        ("signal", "filled"),
    ]
    lost = 4 * (float(stop["stop_price"]) - orders[1]["price"])
    assert orders[0]["pnl"] == pytest.approx(lost, abs=0.01)

    market.hours([2] * 5 + [-1.5] * 8)  # out of the zone and back: another buy signal
    market.check()
    assert log(client)[-1] == ("buy", "Waits for a sell signal after its last exit.")
    market.rise()
    market.check()
    assert log(client)[-1] == ("sell", "Nothing is left of the position.")
    market.fall()
    market.check()
    assert len(sent(alpaca)) == 2


def test_a_sell_signal_frees_the_shares_from_the_stop_loss_first(start, market, alpaca):
    client = start(**SHARES, stop_loss=20)
    market.fall()
    market.check()
    market.trade()
    market.rise()
    market.check()
    assert [o["status"] for o in alpaca.orders if o["is_leg"]] == ["canceled"]
    market.trade()
    assert alpaca.held == {}
    assert state(client)["last_error"] is None


# --- what can go wrong --------------------------------------------------------------------


def test_one_strategy_never_stops_the_others(start, market, alpaca, emails, db):
    """The first failure used to end the check for everybody after it, every minute."""
    no_prices = start("ann", tickers=("QQQ",))
    no_broker = start("bob", broker=False)
    start("cyril")
    market.failing = {"QQQ"}
    market.fall()
    market.check()
    assert sent(alpaca) == [("buy", "$100.00")]
    assert state(no_prices)["last_error"] == "QQQ: the price service did not answer."
    assert state(no_broker)["last_error"] == "No broker is connected, connect Alpaca in settings."

    # Asked again the next minute, but its owner gets one email.
    market.now += pd.Timedelta(minutes=1)
    market.check()
    assert emails.count("RSI needs your attention") == 2
    market.failing = set()
    market.now += pd.Timedelta(minutes=1)
    market.check()
    assert state(no_prices)["last_error"] is None


def test_even_a_mistake_in_the_code_stops_one_ticker_only(start, market, alpaca, monkeypatch):
    from services import automation_service

    rule_signal = automation_service.rule_signal

    def broken(strategy, ticker, now):
        if ticker == "QQQ":
            raise KeyError("oops")
        return rule_signal(strategy, ticker, now)

    monkeypatch.setattr(automation_service, "rule_signal", broken)
    client = start(tickers=("QQQ", "SPY"))
    market.fall()
    market.check()
    assert sent(alpaca) == [("buy", "$100.00")]
    assert state(client)["last_error"] == "QQQ: the check failed, it is a mistake in ATS."


def test_an_order_nobody_understands_does_not_stop_the_others(start, market, alpaca, capsys):
    first, second = start(), start("bob")
    market.fall()
    market.check()
    del alpaca.orders[0]["status"]  # an answer unlike any other
    alpaca.orders[1].update(status="filled", filled_qty="1", filled_avg_price="80")
    alpaca.held["SPY"] = (1.0, 80.0)
    market.now += pd.Timedelta(minutes=1)
    market.check()
    assert "could not be followed" in capsys.readouterr().out
    assert (state(first)["holds"], state(second)["holds"]) == ({}, {"SPY": 1})


def test_a_refused_order_is_tried_again_on_the_next_bar(start, market, alpaca):
    client = start(market_check_frequency="1 Minute")
    alpaca.refusal = "insufficient buying power"
    market.fall()
    market.check()
    assert log(client) == [("buy", "Alpaca: insufficient buying power")]
    assert state(client)["last_error"] == "SPY: Alpaca: insufficient buying power"

    alpaca.refusal = None
    market.now += pd.Timedelta(minutes=1)
    market.check()
    assert sent(alpaca) == []  # the same bar
    market.hours([-1])
    market.check()
    assert sent(alpaca) == [("buy", "$100.00")]
    assert state(client)["last_error"] is None


def test_an_answer_that_got_lost_does_not_buy_twice(start, market, alpaca):
    client = start()
    market.fall()
    alpaca.loses = "answer"
    market.check()
    assert "did not answer" in state(client)["last_error"]

    alpaca.loses = ""
    market.trade()
    assert sent(alpaca) == [("buy", "$100.00")]
    assert "SPY" in state(client)["holds"]
    assert log(client) == [("buy", "Order sent: buy.")]
    assert state(client)["last_error"] is None


def test_the_stop_loss_of_a_lost_answer_is_known_too(start, market, alpaca):
    client = start(**SHARES, stop_loss=5)
    market.fall()
    alpaca.loses = "answer"
    market.check()
    alpaca.loses = ""
    market.trade()
    stop = next(o for o in alpaca.orders if o["is_leg"])
    alpaca.fill_leg(stop["id"], float(stop["stop_price"]))
    market.hours([-6])
    market.check()
    last = client.get("/analytics").json()["orders"][0]
    assert (last["reason"], last["status"]) == ("stop loss", "filled")
    assert last["pnl"] < 0


def test_an_order_that_got_lost_is_sent_again(start, market, alpaca):
    client = start()
    market.fall()
    alpaca.loses = "order"
    market.check()
    assert sent(alpaca) == []

    alpaca.loses = ""
    market.now += pd.Timedelta(minutes=1)
    market.check()
    assert sent(alpaca) == [("buy", "$100.00")]
    assert log(client) == [("buy", "The order got lost."), ("buy", "Order sent: buy $100.00.")]


def test_an_order_that_never_filled_leaves_the_strategy_as_it_was(start, market, alpaca):
    client = start()
    market.fall()
    market.check()
    alpaca.orders[0]["status"] = "expired"
    market.hours([-1])
    market.check()
    assert sent(alpaca) == [("buy", "$100.00")] * 2
    market.trade()

    market.rise()
    market.check()
    alpaca.orders[2]["status"] = "canceled"
    market.hours([1])
    market.check()
    market.trade()
    assert alpaca.held == {}
    assert len(log(client)) == 4


def test_a_partly_filled_sale_leaves_the_rest_for_the_next_signal(start, market, alpaca):
    client = start(**SHARES)
    market.fall()
    market.check()
    market.trade()
    market.rise()
    market.check()
    alpaca.trade("SPY", market.price(), part=0.25)
    alpaca.orders[1]["status"] = "expired"
    market.hours([1])
    market.check()
    assert sent(alpaca) == [("buy", "4"), ("sell", "4"), ("sell", "3")]
    market.trade()
    assert alpaca.held == {}
    assert len([o for o in client.get("/analytics").json()["orders"] if o["pnl"]]) == 2


def test_a_position_closed_by_hand_is_not_sold_again(start, market, alpaca):
    client = start(**SHARES)
    market.fall()
    market.check()
    market.trade()
    assert client.delete("/trades/SPY").status_code == 200
    market.trade()
    market.rise()
    market.check()
    assert log(client)[-1] == ("sell", "Nothing is left of the position.")
    orders = client.get("/analytics").json()["orders"]
    assert (orders[0]["reason"], orders[0]["pnl"]) == ("closed by hand", None)
    market.fall()
    market.check()
    assert sent(alpaca)[-1] == ("buy", "4")


# --- strategies that only tell ------------------------------------------------------------


def test_a_strategy_that_only_notifies_needs_no_broker_and_tells_once(start, market, emails):
    client = start(broker=False, automation_mode="NotifyOnly", market_check_frequency="1 Minute")
    market.fall()
    for _ in range(3):
        market.check()
        market.hours([-0.5])
    assert log(client) == [("buy", "Orders are off, nothing was sent.")]
    assert emails == ["Trading signal: buy SPY"]
    assert client.get("/analytics").json()["orders"] == []  # it never traded

    market.hours([1.5] * 5)  # out of the zone, then a new fall
    market.fall()
    market.check()
    assert len(log(client)) == 2
    market.rise()
    market.check()
    assert [action for action, _ in log(client)] == ["buy", "buy", "sell"]
    assert state(client)["last_signals"] == {"SPY": "sell"}


# --- the neural network -------------------------------------------------------------------


@pytest.fixture
def network(monkeypatch):
    """A trained network whose opinion of the last bar the test sets."""
    from services import network

    class Network:
        says = "hold"
        sure = 0.9

    def predict(strategy_id, bars):
        said = pd.DataFrame({"signal": "hold", "confidence": 0.9}, index=bars.index[30:])
        said.iloc[-1] = [Network.says, Network.sure]
        return said

    monkeypatch.setattr(network, "predict", predict)
    monkeypatch.setattr(network, "exists", lambda strategy_id: True)
    return Network


NETWORK = {
    "strategy_type": "ml_tf",
    "title": "Network",
    "training_ticker": "SPY",
    "training_from_date": "2024-01-01",
    "training_to_date": "2025-12-31",
}


@pytest.mark.parametrize(("change", "reason"), [(1.1, "take profit"), (-0.6, "stop loss")])
def test_the_network_closes_its_positions(start, market, alpaca, network, change, reason):
    """The closing order was never sent, and the check of everybody ended with an error."""
    client = start(**NETWORK, **SHARES)
    network.says, network.sure = "buy", 0.3
    market.check()
    assert sent(alpaca) == []
    network.sure = 0.9
    market.hours([0])
    market.check()
    market.trade()
    assert state(client)["holds"] == {"SPY": 4}

    network.says = "hold"
    market.hours([change])
    market.check()
    market.trade()
    assert sent(alpaca) == [("buy", "4"), ("sell", "4")]
    assert alpaca.held == {}
    assert client.get("/analytics").json()["orders"][0]["reason"] == reason
    assert log(client)[-1] == ("sell", f"{reason.capitalize()}. Order sent: sell 4 shares.")

    network.says = "buy"  # as in the backtest: only after the opposite signal
    market.hours([0])
    market.check()
    assert len(sent(alpaca)) == 2
    for says in ("sell", "buy"):
        network.says = says
        market.hours([0])
        market.check()
    assert sent(alpaca)[2:] == [("buy", "4")]


# --- when -------------------------------------------------------------------------------


def test_a_tick_a_moment_early_still_counts():
    pytest.importorskip("psycopg2")
    from models import Strategy
    from services.automation_service import is_due

    now = dt.datetime(2026, 12, 21, 15, 0)
    strategy = Strategy(market_check_frequency="1 Minute")
    assert is_due(strategy, now)
    strategy.last_checked = now - dt.timedelta(seconds=59.9)
    assert is_due(strategy, now)
    strategy.market_check_frequency = "1 Day"
    assert not is_due(strategy, now)


@pytest.mark.parametrize(
    ("now", "last_day"),
    [
        ("2026-12-21T21:10Z", "2026-12-18"),  # 16:10 in New York: the auction is not in yet
        ("2026-12-21T21:20Z", "2026-12-21"),
        ("2026-12-22T03:00Z", "2026-12-21"),  # the evening in New York
        ("2026-12-22T15:00Z", "2026-12-21"),
    ],
)
def test_a_day_is_finished_after_its_closing_auction(now, last_day):
    from services.signals import finished

    days = pd.DatetimeIndex(["2026-12-18T05:00Z", "2026-12-21T05:00Z", "2026-12-22T05:00Z"])
    bars = pd.DataFrame({"Close": 1.0}, index=days[days <= pd.Timestamp(now)])
    left = finished(bars, "1D", pd.Timestamp(now))
    assert str(left.index[-1].date()) == last_day

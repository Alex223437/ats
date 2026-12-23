"""Evaluation of the forward test (lab.evaluation): the journal through the engine and the
ladder from the journal to the paper account. The account is traded by the real
``lab.mirror`` against a simulated broker whose value is known exactly."""

from __future__ import annotations

import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest

from lab import evaluation, forward, mirror, registry, stats
from lab.data import BarRequest
from lab.engine import CostModel, ExecutionConfig

UNIVERSE = ["AAA", "BBB", "CCC", "DDD"]
CAPITAL = 1_000_000.0
LONG = dict.fromkeys(UNIVERSE, 1.0)


class FakeCalendar:
    """Business days, open 14:30 and close 21:00 UTC (winter hours)."""

    def sessions(self, start, end):
        return [
            forward.Session(
                d.date(),
                pd.Timestamp(f"{d.date()} 14:30", tz="UTC"),
                pd.Timestamp(f"{d.date()} 21:00", tz="UTC"),
            )
            for d in pd.bdate_range(start, end)
        ]


class Market:
    """Raw random-walk bars; splits {(symbol, i): ratio} and dividends {(symbol, i): cash}
    on the morning of day i, and the adjusted bars that follow from them."""

    def __init__(self, n=8, start="2026-12-21", splits=None, dividends=None, seed=0):
        self.days = [stamp.date() for stamp in pd.bdate_range(start, periods=n)]
        self.splits, self.dividends = splits or {}, dividends or {}
        index = pd.DatetimeIndex([f"{d} 05:00" for d in self.days], tz="UTC", name="timestamp")
        rng = np.random.default_rng(seed)
        self.bars = {a: {} for a in evaluation.ADJUSTMENTS}
        for k, symbol in enumerate(UNIVERSE):
            close = (60.0 + 45 * k) * np.exp(np.cumsum(rng.normal(0.0005, 0.012, n)))
            open_ = close * np.exp(rng.normal(0, 0.004, n))
            split, total = np.ones(n), np.ones(n)
            for i in range(n):
                ratio = self.splits.get((symbol, i), 1.0)
                cash = self.dividends.get((symbol, i), 0.0)
                close[i:], open_[i:] = close[i:] / ratio, open_[i:] / ratio
                split[:i] /= ratio
                total[:i] *= (1 - cash / close[i - 1]) / ratio if i else 1.0
            for adjustment, factor in (("raw", 1.0), ("split", split), ("all", total)):
                o, c = open_ * factor, close * factor
                self.bars[adjustment][symbol] = pd.DataFrame(
                    {
                        "open": o,
                        "high": np.maximum(o, c) * 1.002,
                        "low": np.minimum(o, c) * 0.998,
                        "close": c,
                        "volume": 1_000.0,
                    },
                    index=index,
                )

    def get_bars(self, request: BarRequest) -> pd.DataFrame:
        bars = self.bars[request.adjustment][request.symbol]
        return bars[(bars.index >= request.start) & (bars.index <= request.end)]

    def price(self, symbol, day, field):
        return float(self.bars["raw"][symbol][field].iloc[self.days.index(day)])


class PaperAccount:
    """Alpaca's paper account: orders of the morning fill at the open of the day."""

    def __init__(self, market, slippage_bps=0.0, pays_dividends=False):
        self.market, self.slippage = market, slippage_bps / 1e4
        self.pays_dividends = pays_dividends
        self.cash, self.last_equity, self.held = CAPITAL, CAPITAL, {}
        self.orders, self.partial = {}, {}

    def account(self):
        return {
            "status": "ACTIVE",
            "last_equity": str(self.last_equity),
            "equity": str(self.last_equity),
            "cash": str(self.cash),
        }

    def positions(self):
        return dict(self.held)

    def open_orders(self):
        return []

    def order(self, client_order_id):
        return self.orders.get(client_order_id)

    def submit(self, symbol, side, qty, client_order_id):
        order = {"id": client_order_id, "symbol": symbol, "side": side, "qty": qty}
        self.orders[client_order_id] = {**order, "status": "accepted"}
        return self.orders[client_order_id]

    def morning(self, day):
        """Splits and dividends before the open."""
        i = self.market.days.index(day)
        for symbol in list(self.held):
            if self.pays_dividends:
                self.cash += self.held[symbol] * self.market.dividends.get((symbol, i), 0.0)
            self.held[symbol] *= self.market.splits.get((symbol, i), 1.0)

    def session(self, day):
        """The auction and the close of a day."""
        for order in self.orders.values():
            if order["status"] != "accepted":
                continue
            sign = 1 if order["side"] == "buy" else -1
            symbol = order["symbol"]
            filled = min(order["qty"], self.partial.get((symbol, day), order["qty"]))
            price = self.market.price(symbol, day, "open") * (1 + sign * self.slippage)
            order.update(status="filled", filled_qty=filled, filled_avg_price=price)
            self.cash -= sign * filled * price
            self.held[symbol] = self.held.get(symbol, 0.0) + sign * filled
        self.held = {symbol: qty for symbol, qty in self.held.items() if qty}
        self.last_equity = self.cash + sum(
            qty * self.market.price(symbol, day, "close") for symbol, qty in self.held.items()
        )


class World:
    """A forward test: journal records every evening, mirror runs every morning."""

    def __init__(self, root, market, account=None):
        self.registry = root / "frozen" / "2026-12-18"
        self.registry.mkdir(parents=True)
        index = {"universe": UNIVERSE, "frozen_until": "2026-12-18", "strategies": {}}
        (self.registry / registry.REGISTRY).write_text(json.dumps(index))
        self.journal, self.mirror = root / "journal", root / "mirror"
        self.market, self.account = market, account or PaperAccount(market)

    def write_journal(self, i, gboost, catch_up=False, **others):
        days = self.market.days
        paths = forward.record_paths(self.journal)
        anchor = registry.sha256_file(self.registry / registry.REGISTRY)
        following = days[i + 1] if i + 1 < len(days) else days[i] + dt.timedelta(days=1)
        forward.write_record(
            self.journal,
            {
                "day": days[i].isoformat(),
                "for_open_of": following.isoformat(),
                "catch_up": catch_up,
                "image": "test",
                "registry": {"name": self.registry.name, "sha256": anchor},
                "bars": {
                    s: {f: self.market.price(s, days[i], f) for f in ("open", "close")}
                    for s in UNIVERSE
                },
                "positions": {"buy_and_hold": LONG, "gboost": gboost, **others},
                "prev_sha256": registry.sha256_file(paths[-1]) if paths else anchor,
            },
        )

    def play(self, signals, catch_up=(), down=()):
        """Day by day: ``signals[i]`` is recorded on day i and traded on day i + 1."""
        for i, day in enumerate(self.market.days):
            self.account.morning(day)
            if i and i not in down:
                mirror.run(
                    self.registry,
                    self.journal,
                    self.mirror,
                    self.account,
                    self.market,
                    FakeCalendar(),
                    now=pd.Timestamp(f"{day} 12:45", tz="UTC"),
                )
            self.account.session(day)
            self.write_journal(i, signals[min(i, len(signals) - 1)], catch_up=i in catch_up)
        return self

    def evaluate(self, now=None, **kwargs):
        now = now or f"{self.market.days[-1]} 23:00"
        return evaluation.evaluate(
            self.registry,
            self.journal,
            self.mirror,
            self.market,
            FakeCalendar(),
            now=pd.Timestamp(now, tz="UTC"),
            **kwargs,
        )


def effects(result):
    return {item["rung"]: item["effect_bps"] for item in result["gap"]["effects"]}


def assert_adds_up(result):
    gap = result["gap"]
    assert sum(effects(result).values()) == pytest.approx(gap["gap_bps"], abs=1e-6)
    assert gap["gap_bps"] == pytest.approx((gap["account_return"] - gap["journal_return"]) * 1e4)


def test_journal_returns_by_hand(tmp_path):
    # AAA long from the second day, short from the third; the others never trade.
    market = Market(n=4)
    days = market.days
    flat = dict.fromkeys(UNIVERSE, 0.0)
    signals = {days[0]: {**flat, "AAA": 1.0}, days[1]: {**flat, "AAA": -1.0}, days[2]: flat}
    portfolio = evaluation.journal_portfolio(
        signals, market.bars["all"], days, ExecutionConfig(costs=CostModel())
    )
    o, c = (market.bars["all"]["AAA"][field].to_numpy() for field in ("open", "close"))
    second = c[1] / o[1]
    third = (o[2] / c[1]) * (2 - c[2] / o[2])  # the long is closed, the short opened at the open
    fourth = (2 - o[3] / o[2]) / (2 - c[2] / o[2])  # the short is closed at the open
    expected = (np.array([second, third, fourth]) - 1) / 4
    np.testing.assert_allclose(portfolio.returns, expected, rtol=1e-12)
    assert list(portfolio.returns.index) == [day.isoformat() for day in days[1:]]
    assert portfolio.exposure == pytest.approx(2 / 3 / 4)
    assert portfolio.position_changes == 3


def test_a_perfect_broker_leaves_only_the_rules_of_the_account(tmp_path):
    result = World(tmp_path, Market()).play([LONG]).evaluate()
    gap, found = result["gap"], effects(result)
    assert gap["days"] == 6  # traded on days 1..7, the last one is settled a day later
    assert result["days"] == 7
    for name in ("long_only", "price_only", "traded_days", "filled_quantities", "fill_prices"):
        assert found[name] == pytest.approx(0, abs=1e-6), name
    assert found["reported_value"] == pytest.approx(0, abs=1e-6)
    assert found["no_costs"] == pytest.approx(5, rel=0.1)  # one entry at 5 bps
    assert gap["other_cash"] == pytest.approx(0, abs=1e-6)
    assert gap["fills"]["filled"] == gap["fills"]["orders"] >= 4
    assert gap["days_not_traded"] == [] and gap["held_mismatch"] == {}
    assert_adds_up(result)


def test_paid_prices_and_partial_fills_have_their_own_rungs(tmp_path):
    market = Market()
    account = PaperAccount(market, slippage_bps=20)
    account.partial[("BBB", market.days[1])] = 100
    result = World(tmp_path, market, account).play([LONG]).evaluate()
    found, fills = effects(result), result["gap"]["fills"]
    # 20 bps on everything bought (the missing BBB shares follow a day later).
    assert found["fill_prices"] == pytest.approx(-20, rel=0.05)
    assert fills["slippage"]["mean_bps"] == pytest.approx(20)
    assert fills["partial"] == 1 and 0 < fills["filled_share"] < 1
    # BBB was held a day late: its first close against its next open is missing.
    price = market.price
    second, third = market.days[1:3]
    missed = (price("BBB", third, "open") / price("BBB", second, "open") - 1) * 0.25 * 1e4
    assert found["filled_quantities"] == pytest.approx(-missed, abs=2)
    assert found["reported_value"] == pytest.approx(0, abs=1e-6)
    assert_adds_up(result)


def test_a_changed_rule_is_named_and_its_orders_are_counted_apart(tmp_path, monkeypatch):
    # As it happened: the orders of the first day expire, then the mirror changes their type.
    market = Market()
    first, second = market.days[1:3]
    account = PaperAccount(market)
    account.partial = {(symbol, first): 0 for symbol in UNIVERSE}
    now, run = mirror.RULES, mirror.run
    auction = {**now, "order": "market, time_in_force=opg, sells first"}

    def run_by_the_rules_of_the_day(*args, **kwargs):
        rules = auction if kwargs["now"].date() == first else now
        monkeypatch.setattr(mirror, "RULES", rules)
        return run(*args, **kwargs)

    monkeypatch.setattr(mirror, "run", run_by_the_rules_of_the_day)
    result = World(tmp_path, market, account).play([LONG]).evaluate()

    gap = result["gap"]
    assert gap["rule_changes"] == [
        {
            "day": second.isoformat(),
            "rule": "order",
            "before": auction["order"],
            "after": now["order"],
        }
    ]
    before, after = (gap["fills_by_order"][rules["order"]] for rules in (auction, now))
    assert (before["orders"], before["not_filled"], before["filled_share"]) == (4, 4, 0.0)
    assert after["filled"] == after["orders"] == gap["fills"]["orders"] - 4
    # The day in cash is an effect of the missing fills, and of nothing else.
    assert abs(effects(result)["filled_quantities"]) > 1
    assert effects(result)["fill_prices"] == pytest.approx(0, abs=1e-6)
    assert_adds_up(result)
    text = evaluation.summary(result)
    assert f"from {second} order: {now['order']} (before: {auction['order']})" in text
    assert f"{auction['order']}: 4 orders, 0 filled, 0 partial, 4 not filled\n" in text


def test_short_signals_are_flat_in_the_account(tmp_path):
    market = Market()
    signal = {**dict.fromkeys(UNIVERSE, 0.0), "CCC": -1.0}
    result = World(tmp_path, market).play([signal]).evaluate()
    gap = result["gap"]
    # Only the short trades: the account stays in cash and gives up its whole result.
    assert gap["account_return"] == 0 and gap["fills"]["orders"] == 0
    assert gap["journal_return"] != 0
    assert effects(result)["long_only"] == pytest.approx(-gap["journal_return"] * 1e4)
    assert gap["fills"]["filled_share"] is None and gap["fills"]["slippage"] is None
    assert_adds_up(result)


def test_dividends_are_missing_unless_the_broker_books_them(tmp_path):
    market = Market(dividends={("AAA", 3): 1.5})
    result = World(tmp_path / "without", market).play([LONG]).evaluate()
    paid = 1.5 / market.price("AAA", market.days[2], "close") * 0.25 * 1e4
    assert effects(result)["price_only"] == pytest.approx(-paid, rel=0.1)
    assert effects(result)["reported_value"] == pytest.approx(0, abs=1e-6)

    account = PaperAccount(market, pays_dividends=True)
    result = World(tmp_path / "with", market, account).play([LONG]).evaluate()
    assert effects(result)["reported_value"] == pytest.approx(paid, rel=0.1)
    assert result["gap"]["other_cash"] == pytest.approx(paid / 1e4 * CAPITAL, rel=0.1)
    assert_adds_up(result)


def test_a_split_changes_the_shares_not_the_value(tmp_path):
    market = Market(splits={("BBB", 4): 2.0, ("DDD", 5): 3.0})
    result = World(tmp_path, market).play([LONG]).evaluate()
    assert result["gap"]["splits"] == [
        {"day": market.days[4].isoformat(), "symbol": "BBB", "ratio": 2.0},
        {"day": market.days[5].isoformat(), "symbol": "DDD", "ratio": 3.0},
    ]
    for name in ("price_only", "traded_days", "reported_value"):
        assert effects(result)[name] == pytest.approx(0, abs=1e-6), name
    assert_adds_up(result)
    # The journal's close is from before the split, the holdings are not: the mirror sells
    # half of BBB that morning and buys it back a day later. A known limit of its rules.
    sold = json.loads(forward.record_path(tmp_path / "mirror", market.days[4]).read_text())
    assert [(o["symbol"], o["side"]) for o in sold["orders"]] == [("BBB", "sell")]


def test_days_without_trading_are_one_rung(tmp_path):
    # Day 3 is caught up too late (skipped), on day 5 the server is down altogether.
    market = Market(n=9)
    flat = dict.fromkeys(UNIVERSE, 0.0)
    signals = [LONG, LONG, flat, LONG, flat, flat, LONG, LONG, LONG]
    world = World(tmp_path, market).play(signals, catch_up={2}, down={5})
    result = world.evaluate()
    days = [day.isoformat() for day in market.days]
    assert result["gap"]["days_not_traded"] == [
        {"day": days[3], "reason": "the journal record was written after this open"},
        {"day": days[5], "reason": "no mirror record"},
    ]
    assert result["records"]["catch_up"] == [days[2]]
    assert abs(effects(result)["traded_days"]) > 1
    for name in ("filled_quantities", "fill_prices", "reported_value"):
        assert effects(result)[name] == pytest.approx(0, abs=1e-6), name
    # The value at the close before the missing run is not recorded anywhere.
    levels = result["gap"]["levels"]
    assert [
        d for d, v in zip(levels["days"], levels["reported_value"], strict=True) if v is None
    ] == [days[4]]
    assert_adds_up(result)


def test_only_final_days_count_and_the_gap_waits_for_a_second_record(tmp_path):
    world = World(tmp_path, Market(n=3)).play([LONG])
    early = world.evaluate(now=f"{world.market.days[1]} 23:00")
    assert early["days"] == 1 and early["last_day"] == world.market.days[1].isoformat()
    with pytest.raises(evaluation.EvaluationError, match="no final trading day"):
        world.evaluate(now=f"{world.market.days[1]} 21:30")

    single = World(tmp_path / "single", Market(n=2)).play([LONG]).evaluate()
    assert single["gap"] is None and "next mirror record" in single["gap_missing"]
    assert "not yet" in evaluation.summary(single)


def test_sharpe_ratios_and_tests_only_with_enough_days(tmp_path):
    short = World(tmp_path / "short", Market(n=20)).play([LONG]).evaluate()
    assert short["comparison"] is None
    assert "sharpe" not in short["strategies"]["gboost"]
    assert short["gap"]["tracking_error"] is None

    n = stats.MIN_COMPARISON_DAYS + 2
    signal = {**LONG, "AAA": 0.0}
    result = World(tmp_path / "long", Market(n=n)).play([signal]).evaluate(reps=200)
    assert set(result["comparison"]["strategies"]) == {"gboost"}
    assert result["strategies"]["gboost"]["sharpe"] is not None
    assert result["gap"]["tracking_error"] > 0
    text = evaluation.summary(result)
    assert "gboost" in text and "gap" in text
    assert_adds_up(result)


def test_revised_prices_are_listed(tmp_path):
    world = World(tmp_path, Market(n=4)).play([LONG])
    assert world.evaluate()["price_revisions"] == []
    stamp = world.market.bars["raw"]["CCC"].index[1]
    world.market.bars["raw"]["CCC"].loc[stamp, "close"] *= 1.001
    revised = world.evaluate()["price_revisions"]
    assert [(item["day"], item["symbol"]) for item in revised] == [
        (world.market.days[1].isoformat(), "CCC")
    ]
    assert revised[0]["close_bps"] == pytest.approx(10) and revised[0]["open_bps"] == 0


def test_missing_bars_and_changed_records_are_refused(tmp_path):
    world = World(tmp_path, Market(n=5)).play([LONG])
    bars = world.market.bars["split"]
    whole = bars["DDD"]
    bars["DDD"] = whole.drop(whole.index[2])
    with pytest.raises(evaluation.EvaluationError, match="DDD"):
        world.evaluate()
    bars["DDD"] = whole
    path = forward.record_paths(world.mirror)[1]
    path.write_text(path.read_text().replace('"gboost"', '"logreg"'))
    with pytest.raises(mirror.MirrorError):
        world.evaluate()


def test_the_command_line_never_overwrites_a_result(tmp_path, monkeypatch, capsys):
    world = World(tmp_path, Market(n=5, start="2026-01-05")).play([LONG])
    monkeypatch.setattr(evaluation, "AlpacaBarSource", lambda: world.market)
    monkeypatch.setattr(forward, "AlpacaCalendar", FakeCalendar)
    out = tmp_path / "evaluation" / "result.json"
    args = ["--registry", str(world.registry), "--journal", str(world.journal)]
    args += ["--mirror", str(world.mirror), "--out", str(out)]
    assert evaluation.main(args) == 0
    assert json.loads(out.read_text())["gap"]["strategy"] == "gboost"
    assert "Journal and account of gboost" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="never overwritten"):
        evaluation.main(args)


def test_the_command_line_says_when_there_is_nothing_to_evaluate(tmp_path, monkeypatch):
    world = World(tmp_path, Market(n=1, start="2040-01-02")).play([LONG])
    monkeypatch.setattr(evaluation, "AlpacaBarSource", lambda: world.market)
    monkeypatch.setattr(forward, "AlpacaCalendar", FakeCalendar)
    args = ["--registry", str(world.registry), "--journal", str(world.journal)]
    with pytest.raises(SystemExit, match="no final trading day"):
        evaluation.main(args)

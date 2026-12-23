"""Paper mirror (lab.mirror): the order plan, a day of orders and the next day's fills,
repeated and crashed runs, skipped days, refusals of an account the mirror does not have
to itself, the record chain, and the mapping of Alpaca's paper trading API."""

from __future__ import annotations

import datetime as dt
import json

import pandas as pd
import pytest

from lab import forward, mirror, registry
from lab.data import BarRequest

UNIVERSE = ["AAA", "BBB", "CCC", "DDD"]
CLOSES = {"AAA": 100.0, "BBB": 50.0, "CCC": 20.0, "DDD": 333.0}
# Slot 25 000 of 100 000: AAA 250 shares, DDD floor(75.08) = 75; the short BBB is flat.
SIGNAL = {"AAA": 1.0, "BBB": -1.0, "CCC": 0.0, "DDD": 1.0}


def at(text):
    return pd.Timestamp(text, tz="UTC")


def day(text):
    return dt.date.fromisoformat(text)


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


class FakeSource:
    """Raw daily bars with only the open: {(symbol, day): open}."""

    def __init__(self, opens=None):
        self.opens = opens or {}

    def get_bars(self, request: BarRequest) -> pd.DataFrame:
        assert request.adjustment == "raw"
        price = self.opens.get((request.symbol, request.start.date()))
        stamps = [pd.Timestamp(f"{request.start.date()} 05:00", tz="UTC")] if price else []
        return pd.DataFrame(
            {"open": [price] if price else []}, index=pd.DatetimeIndex(stamps, name="timestamp")
        )


class FakeBroker:
    """A paper account: orders wait for ``open_auction``, the equity stays put."""

    def __init__(self, equity=100_000.0, held=None, status="ACTIVE"):
        self.equity, self.status = equity, status
        self.held = dict(held or {})
        self.orders: dict[str, dict] = {}
        self.sent: list[str] = []
        self.reject: dict[str, str] = {}

    def account(self):
        value = str(self.equity)
        return {
            "status": self.status,
            "currency": "USD",
            "last_equity": value,
            "equity": value,
            "cash": value,
            "buying_power": str(2 * self.equity),
        }

    def positions(self):
        return {symbol: float(qty) for symbol, qty in self.held.items()}

    def open_orders(self):
        return [order for order in self.orders.values() if order["status"] == "accepted"]

    def order(self, client_order_id):
        return self.orders.get(client_order_id)

    def submit(self, symbol, side, qty, client_order_id):
        if symbol in self.reject:
            raise mirror.BrokerError(403, self.reject[symbol])
        assert client_order_id not in self.orders
        self.sent.append(client_order_id)
        self.orders[client_order_id] = {
            "id": f"id-{client_order_id}",
            "client_order_id": client_order_id,
            "symbol": symbol,
            "side": side,
            "qty": str(qty),
            "filled_qty": "0",
            "filled_avg_price": None,
            "status": "accepted",
            "time_in_force": "day",
        }
        return self.orders[client_order_id]

    def open_auction(self, prices, partial=None):
        """The open: waiting orders fill at ``prices``, ``partial`` caps the quantity."""
        partial = partial or {}
        for order in self.orders.values():
            if order["status"] != "accepted":
                continue
            symbol, qty = order["symbol"], int(order["qty"])
            filled = partial.get(symbol, qty)
            order.update(
                status="filled" if filled == qty else "canceled",
                filled_qty=str(filled),
                filled_avg_price=str(prices[symbol]),
            )
            held = self.held.get(symbol, 0) + (filled if order["side"] == "buy" else -filled)
            if held:
                self.held[symbol] = held
            else:
                self.held.pop(symbol, None)


@pytest.fixture
def dirs(tmp_path):
    registry_dir = tmp_path / "frozen" / "2026-12-18"
    registry_dir.mkdir(parents=True)
    index = {"format": 1, "universe": UNIVERSE, "frozen_until": "2026-12-18", "strategies": {}}
    (registry_dir / registry.REGISTRY).write_text(json.dumps(index))
    return registry_dir, tmp_path / "journal", tmp_path / "mirror"


def add_signal(dirs, on, for_open_of, positions, catch_up=False):
    """A journal record of ``lab.forward`` (only the fields the mirror reads)."""
    registry_dir, journal, _ = dirs
    paths = forward.record_paths(journal)
    anchor = registry.sha256_file(registry_dir / registry.REGISTRY)
    record = {
        "day": on,
        "for_open_of": for_open_of,
        "catch_up": catch_up,
        "registry": {"name": registry_dir.name, "sha256": anchor},
        "bars": {symbol: {"close": CLOSES[symbol]} for symbol in UNIVERSE},
        "positions": {"gboost": dict(positions), "logreg": dict.fromkeys(UNIVERSE, 1.0)},
        "prev_sha256": registry.sha256_file(paths[-1]) if paths else anchor,
    }
    return forward.write_record(journal, record)


def run(dirs, broker, now, source=None, **kwargs):
    registry_dir, journal, mirror_dir = dirs
    return mirror.run(
        registry_dir,
        journal,
        mirror_dir,
        broker,
        source or FakeSource(),
        FakeCalendar(),
        now=at(now),
        **kwargs,
    )


def orders(record):
    return [(order["symbol"], order["side"], order["qty"]) for order in record["orders"]]


def test_the_plan_is_long_only_in_whole_shares_and_sells_first():
    targets, planned = mirror.plan(SIGNAL, CLOSES, {"BBB": 10, "CCC": 5}, 100_000.0)
    assert {symbol: t["target"] for symbol, t in targets.items()} == {
        "AAA": 250,
        "BBB": 0,
        "CCC": 0,
        "DDD": 75,
    }
    assert planned == [
        {"symbol": "BBB", "side": "sell", "qty": 10},
        {"symbol": "CCC", "side": "sell", "qty": 5},
        {"symbol": "AAA", "side": "buy", "qty": 250},
        {"symbol": "DDD", "side": "buy", "qty": 75},
    ]


def test_small_rebalancing_stays_in_the_band_a_change_to_or_from_zero_never_does():
    # Band 2 % of a 25 000 slot = 500: AAA 4 × 100 is kept, BBB 12 × 50 is traded.
    held = {"AAA": 246, "BBB": 488, "CCC": 1}
    targets, planned = mirror.plan(
        dict.fromkeys(["AAA", "BBB", "DDD"], 1.0) | {"CCC": 0.0}, CLOSES, held, 100_000.0
    )
    assert targets["AAA"]["order"] == 0
    assert planned == [
        {"symbol": "CCC", "side": "sell", "qty": 1},
        {"symbol": "BBB", "side": "buy", "qty": 12},
        {"symbol": "DDD", "side": "buy", "qty": 75},
    ]


def test_slippage_is_a_cost_for_buys_and_sells_alike():
    assert mirror.slippage_bps("buy", 100.05, 100.0) == pytest.approx(5.0)
    assert mirror.slippage_bps("sell", 99.95, 100.0) == pytest.approx(5.0)
    assert mirror.slippage_bps("sell", 100.05, 100.0) == pytest.approx(-5.0)
    assert mirror.slippage_bps("buy", None, 100.0) is None
    assert mirror.slippage_bps("buy", 100.0, None) is None


def test_the_first_run_sends_its_orders_for_todays_open(dirs):
    registry_dir, journal, mirror_dir = dirs
    signal = add_signal(dirs, "2026-12-21", "2026-12-22", SIGNAL)
    broker = FakeBroker()
    record = run(dirs, broker, "2026-12-22 12:45")

    assert record["status"] == "submitted" and record["previous"] is None
    assert orders(record) == [("AAA", "buy", 250), ("DDD", "buy", 75)]
    assert broker.sent == ["mirror-2026-12-22-AAA", "mirror-2026-12-22-DDD"]
    assert {order["status"] for order in record["orders"]} == {"accepted"}
    assert record["journal"] == {"day": "2026-12-21", "sha256": registry.sha256_file(signal)}
    assert record["prev_sha256"] == registry.sha256_file(registry_dir / registry.REGISTRY)
    assert record["account"]["last_equity"] == 100_000.0
    stored = forward.record_path(mirror_dir, day("2026-12-22")).read_text()
    assert json.loads(stored) == json.loads(json.dumps(record))
    assert mirror.verify(mirror_dir, journal, registry_dir) == 1


def test_a_repeated_run_does_nothing_and_a_crashed_run_sends_no_order_twice(dirs):
    add_signal(dirs, "2026-12-21", "2026-12-22", SIGNAL)
    broker = FakeBroker()
    # A run that sent AAA and died before writing its record: the next run finds AAA.
    broker.submit("AAA", "buy", 250, "mirror-2026-12-22-AAA")
    record = run(dirs, broker, "2026-12-22 12:45")
    assert broker.sent == ["mirror-2026-12-22-AAA", "mirror-2026-12-22-DDD"]
    assert record["orders"][0]["id"] == "id-mirror-2026-12-22-AAA"

    assert run(dirs, broker, "2026-12-22 13:15") is None
    assert len(broker.sent) == 2


def test_the_next_run_reconciles_the_fills_against_the_raw_open(dirs):
    registry_dir, journal, mirror_dir = dirs
    add_signal(dirs, "2026-12-21", "2026-12-22", SIGNAL)
    broker = FakeBroker()
    run(dirs, broker, "2026-12-22 12:45")
    # The open of 22 December: AAA buys at the ask 5 bps over the open, DDD 74 of 75.
    broker.open_auction({"AAA": 100.05, "DDD": 333.0}, partial={"DDD": 74})
    add_signal(dirs, "2026-12-22", "2026-12-23", {"AAA": 0.0, "BBB": 1.0, "CCC": 0.0, "DDD": 1.0})
    source = FakeSource({("AAA", day("2026-12-22")): 100.0, ("DDD", day("2026-12-22")): 333.0})
    record = run(dirs, broker, "2026-12-23 12:45", source=source)

    fills = {fill["symbol"]: fill for fill in record["previous"]["fills"]}
    assert fills["AAA"]["status"] == "filled" and fills["AAA"]["filled_qty"] == 250
    assert fills["AAA"]["slippage_bps"] == pytest.approx(5.0)
    assert fills["DDD"]["status"] == "canceled" and fills["DDD"]["filled_qty"] == 74
    assert fills["DDD"]["slippage_bps"] == pytest.approx(0.0)
    assert record["previous"]["held_mismatch"] == {}
    assert record["held"] == {"AAA": 250, "DDD": 74}
    # AAA goes flat, BBB starts, DDD one share short (333 < 500) stays inside the band.
    assert orders(record) == [("AAA", "sell", 250), ("BBB", "buy", 500)]
    assert mirror.verify(mirror_dir, journal, registry_dir) == 2


def test_a_trade_outside_the_mirror_shows_up_as_a_held_mismatch(dirs):
    add_signal(dirs, "2026-12-21", "2026-12-22", SIGNAL)
    broker = FakeBroker()
    run(dirs, broker, "2026-12-22 12:45")
    broker.open_auction({"AAA": 100.0, "DDD": 333.0})
    broker.held["AAA"] -= 10  # someone sold 10 shares by hand
    add_signal(dirs, "2026-12-22", "2026-12-23", SIGNAL)
    record = run(dirs, broker, "2026-12-23 12:45")
    assert record["previous"]["held_mismatch"] == {"AAA": [250.0, 240.0]}
    assert ("AAA", "buy", 10) in orders(record)


def test_days_that_cannot_be_traded_are_recorded_as_skipped(dirs):
    registry_dir, journal, mirror_dir = dirs
    broker = FakeBroker()
    # Before the first journal record there is nothing to mirror and nothing is written.
    assert run(dirs, broker, "2026-12-21 12:45") is None
    assert not mirror_dir.exists()

    add_signal(dirs, "2026-12-21", "2026-12-22", SIGNAL)
    run(dirs, broker, "2026-12-22 12:45")
    broker.open_auction({"AAA": 100.0, "DDD": 333.0})
    # The forward run of 22 December failed: no record for the open of the 23rd.
    record = run(dirs, broker, "2026-12-23 12:45")
    assert (record["status"], record["reason"]) == ("skipped", "no journal record for this open")
    assert record["orders"] == [] and len(record["previous"]["fills"]) == 2

    # Caught up later (22nd, too late to trade) and on time (23rd); a run at 14:26 UTC
    # is past the cutoff (9:25 ET).
    add_signal(dirs, "2026-12-22", "2026-12-23", SIGNAL, catch_up=True)
    add_signal(dirs, "2026-12-23", "2026-12-24", SIGNAL)
    record = run(dirs, broker, "2026-12-24 14:26")
    assert record["reason"] == "too late for the open"

    add_signal(dirs, "2026-12-24", "2026-12-25", SIGNAL, catch_up=True)
    record = run(dirs, broker, "2026-12-25 12:45")
    assert record["reason"] == "the journal record was written after this open"

    assert run(dirs, broker, "2026-12-26 12:45") is None  # Saturday
    assert mirror.verify(mirror_dir, journal, registry_dir) == 4
    assert len(broker.sent) == 2


@pytest.mark.parametrize("case", ["positions", "foreign order", "inactive"])
def test_the_first_run_needs_an_account_of_its_own(dirs, case):
    add_signal(dirs, "2026-12-21", "2026-12-22", SIGNAL)
    broker = FakeBroker(
        held={"AAA": 5} if case == "positions" else None,
        status="ACCOUNT_UPDATED" if case == "inactive" else "ACTIVE",
    )
    if case == "foreign order":
        broker.orders["manual"] = {
            "client_order_id": "web-1",
            "symbol": "SPY",
            "status": "accepted",
        }
    with pytest.raises(mirror.MirrorError):
        run(dirs, broker, "2026-12-22 12:45")
    assert broker.sent == [] and not dirs[2].exists()


def test_a_later_run_refuses_foreign_and_short_positions(dirs):
    add_signal(dirs, "2026-12-21", "2026-12-22", SIGNAL)
    broker = FakeBroker()
    run(dirs, broker, "2026-12-22 12:45")
    broker.open_auction({"AAA": 100.0, "DDD": 333.0})
    add_signal(dirs, "2026-12-22", "2026-12-23", SIGNAL)

    broker.held["ZZZ"] = 3
    with pytest.raises(mirror.MirrorError, match="outside the universe"):
        run(dirs, broker, "2026-12-23 12:45")
    del broker.held["ZZZ"]
    broker.held["AAA"] = -250
    with pytest.raises(mirror.MirrorError, match="short positions"):
        run(dirs, broker, "2026-12-23 12:45")
    broker.held["AAA"] = 250
    with pytest.raises(mirror.MirrorError, match="trades gboost, not logreg"):
        run(dirs, broker, "2026-12-23 12:45", strategy="logreg")


def test_a_rejected_order_is_recorded_and_the_others_are_sent(dirs):
    add_signal(dirs, "2026-12-21", "2026-12-22", SIGNAL)
    broker = FakeBroker()
    broker.reject = {"AAA": "insufficient buying power"}
    record = run(dirs, broker, "2026-12-22 12:45")
    assert [(order["symbol"], order["status"]) for order in record["orders"]] == [
        ("AAA", "rejected"),
        ("DDD", "accepted"),
    ]
    assert "insufficient buying power" in record["orders"][0]["error"]

    broker.open_auction({"DDD": 333.0})
    add_signal(dirs, "2026-12-22", "2026-12-23", SIGNAL)
    record = run(dirs, broker, "2026-12-23 12:45")
    rejected = record["previous"]["fills"][0]
    assert (rejected["status"], rejected["filled_qty"], rejected["slippage_bps"]) == (
        "rejected",
        0.0,
        None,
    )


def test_a_dry_run_sends_and_writes_nothing(dirs):
    add_signal(dirs, "2026-12-21", "2026-12-22", SIGNAL)
    broker = FakeBroker()
    record = run(dirs, broker, "2026-12-22 12:45", dry_run=True)
    assert orders(record) == [("AAA", "buy", 250), ("DDD", "buy", 75)]
    assert broker.sent == [] and not dirs[2].exists()


def test_verify_detects_a_changed_record_and_a_changed_journal(dirs, capsys):
    registry_dir, journal, mirror_dir = dirs
    signal = add_signal(dirs, "2026-12-21", "2026-12-22", SIGNAL)
    broker = FakeBroker()
    run(dirs, broker, "2026-12-22 12:45")
    broker.open_auction({"AAA": 100.0, "DDD": 333.0})
    add_signal(dirs, "2026-12-22", "2026-12-23", SIGNAL)
    run(dirs, broker, "2026-12-23 12:45")
    args = ["verify", "--registry", str(registry_dir), "--journal", str(journal)]
    assert mirror.main([*args, "--mirror", str(mirror_dir)]) == 0
    assert "2 records" in capsys.readouterr().out

    first = forward.record_path(mirror_dir, day("2026-12-22"))
    original = first.read_text()
    first.write_text(original.replace('"qty": 250', '"qty": 251'))
    with pytest.raises(mirror.MirrorError, match="hash chain"):
        mirror.verify(mirror_dir, journal, registry_dir)
    first.write_text(original)

    signal.write_text(signal.read_text().replace('"AAA": 1.0', '"AAA": 0.0', 1))
    with pytest.raises(mirror.MirrorError, match="journal record 2026-12-21"):
        mirror.verify(mirror_dir, journal, registry_dir)


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code, self._payload = status_code, payload
        self.text = json.dumps(payload)

    def json(self):
        return self._payload


class FakeSession:
    """Answers requests in the given order, checking the method and the path."""

    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def request(self, method, url, params=None, json=None, headers=None, timeout=None):
        expected_method, path, status, payload = self.answers.pop(0)
        assert (method, url) == (expected_method, mirror.PAPER_URL + path)
        self.calls.append({"method": method, "params": params, "json": json, "headers": headers})
        return FakeResponse(status, payload)


def test_the_paper_broker_maps_alpacas_trading_api(monkeypatch):
    monkeypatch.setenv("ALPACA_API_KEY", "platform-key")
    cid = "mirror-2026-12-22-AAA"
    session = FakeSession(
        [
            (
                "GET",
                "/v2/positions",
                200,
                [
                    {"symbol": "AAA", "qty": "250", "side": "long"},
                    {"symbol": "BBB", "qty": "-10", "side": "short"},
                ],
            ),
            ("GET", "/v2/orders:by_client_order_id", 404, {"message": "order not found"}),
            ("POST", "/v2/orders", 503, {}),
            ("POST", "/v2/orders", 422, {"message": "client_order_id must be unique"}),
            ("GET", "/v2/orders:by_client_order_id", 200, {"id": "o1", "status": "accepted"}),
            ("POST", "/v2/orders", 403, {"message": "insufficient buying power"}),
        ]
    )
    broker = mirror.AlpacaPaperBroker("mirror-key", "secret", session=session, sleep=lambda s: None)
    assert broker.positions() == {"AAA": 250.0, "BBB": -10.0}
    assert broker.order(cid) is None
    # The first POST got through although Alpaca answered 503: the retry finds the order.
    assert broker.submit("AAA", "buy", 250, cid)["id"] == "o1"
    assert session.calls[2]["json"] == {
        "symbol": "AAA",
        "qty": "250",
        "side": "buy",
        "type": "market",
        "time_in_force": "day",
        "client_order_id": cid,
    }
    # What a record says about its orders is what the broker was sent.
    assert f"time_in_force={session.calls[2]['json']['time_in_force']}," in mirror.RULES["order"]
    assert session.calls[0]["headers"]["APCA-API-KEY-ID"] == "mirror-key"
    with pytest.raises(mirror.BrokerError, match="insufficient buying power"):
        broker.submit("BBB", "buy", 1, "mirror-2026-12-22-BBB")

    with pytest.raises(mirror.MirrorError, match="own paper account"):
        mirror.AlpacaPaperBroker("platform-key", "secret", session=session)
    monkeypatch.delenv("MIRROR_ALPACA_API_KEY", raising=False)
    monkeypatch.delenv("MIRROR_ALPACA_API_SECRET", raising=False)
    with pytest.raises(mirror.MirrorError, match="missing credentials"):
        mirror.AlpacaPaperBroker(session=session)

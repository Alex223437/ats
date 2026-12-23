"""Paper mirror: one frozen strategy of the forward test traded on an Alpaca paper account.

Every trading day before the open, ``run``:

1. reconciles the orders of the previous mirror record: the fill price and quantity of
   every order against the open of that session's raw daily bar (positive
   ``slippage_bps`` is a cost, for buys and sells alike), and the positions now held
   against the ones the fills imply (``held_mismatch``: a split, a manual trade);
2. takes the journal record meant for today's open (``for_open_of``, ``lab.forward``)
   and the positions of one strategy, long only (a short position is flat);
3. sizes one equal slot of the equity at the last close per instrument of the universe,
   in whole shares rounded down at the journal's last close; an instrument is traded
   when its target changes from or to zero, or when the difference exceeds ``BAND``
   of a slot;
4. sends market orders that wait for the open (``time_in_force=day``, sells first) with
   client order ids ``mirror-<day>-<symbol>``, so a repeated run finds them instead of
   sending them twice;
5. writes one record ``<mirror>/<YYYY>/<day>.json``, never rewritten and chained by
   ``prev_sha256`` from ``registry.json`` (``verify``). A day that cannot be traded (no
   journal record for this open, too late for it) is recorded as ``skipped``.

What a paper account measures: Alpaca fills the waiting orders in the first minutes after
the open at the quote of that moment (buys at the ask, sells at the bid), in random parts
and without market impact, fees or dividends. The mirror thus measures how the strategy is
carried out through a broker (long only, whole shares, cash, rejected orders, the spread
and the delay at the open), not the price of real auction fills.

The records of 2026-12-22 and 2026-12-23 were sent as market-on-open orders (``opg``). A
real opening auction fills those; the paper account holds no auction, it treats them as
market orders and cancels whatever is not filled right after the open. On the first day 17
of 20 orders expired with nothing bought and two were filled in part, so 90 % of the account
stayed in cash. Every record says by which ``rules`` it traded.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol

import pandas as pd
import requests

from . import forward, registry
from .data import AlpacaBarSource, BarRequest

FORMAT = 1
# Paper only: live keys do not authenticate here, so the mirror cannot trade real money.
PAPER_URL = "https://paper-api.alpaca.markets"
DEFAULT_STRATEGY = "gboost"
# Rebalancing band, a fraction of an instrument's slot.
BAND = 0.02
# The orders have to wait for the open; the mirror stops a few minutes before it.
CUTOFF_BEFORE_OPEN = pd.Timedelta(minutes=5)
# In force until the close: "opg", the opening auction, expires unfilled in paper trading.
TIME_IN_FORCE = "day"
CLIENT_PREFIX = "mirror"
RETRY_STATUSES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
ORDER_FIELDS = (
    "id",
    "client_order_id",
    "symbol",
    "side",
    "qty",
    "filled_qty",
    "filled_avg_price",
    "status",
    "time_in_force",
    "submitted_at",
    "filled_at",
    "canceled_at",
    "expired_at",
)
RULES = {
    "long_only": True,
    "sizing": "floor(last_equity / instruments * max(position, 0) / journal close)",
    "band": BAND,
    "order": f"market, time_in_force={TIME_IN_FORCE}, sells first",
}


class MirrorError(RuntimeError):
    """The mirror cannot go on as it is (credentials, the account, a broken chain)."""


class BrokerError(RuntimeError):
    """Alpaca refused a request (an order that is rejected, bad credentials)."""

    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}: {message}")
        self.status, self.message = status, message


class Broker(Protocol):
    def account(self) -> dict[str, Any]: ...

    def positions(self) -> dict[str, float]: ...

    def open_orders(self) -> list[dict[str, Any]]: ...

    def order(self, client_order_id: str) -> dict[str, Any] | None: ...

    def submit(self, symbol: str, side: str, qty: int, client_order_id: str) -> dict[str, Any]: ...


class AlpacaPaperBroker:
    """The trading API of the mirror's own Alpaca paper account.

    Credentials default to ``MIRROR_ALPACA_API_KEY`` and ``MIRROR_ALPACA_API_SECRET``;
    the platform's paper account (``ALPACA_API_KEY``) is refused, its trades would mix
    with the mirror's.
    """

    def __init__(
        self,
        api_key: str | None = None,
        api_secret: str | None = None,
        *,
        session: Any = None,
        timeout_seconds: float = 30.0,
        max_retries: int = 3,
        backoff_seconds: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ):
        api_key = api_key or os.getenv("MIRROR_ALPACA_API_KEY")
        api_secret = api_secret or os.getenv("MIRROR_ALPACA_API_SECRET")
        if not api_key or not api_secret:
            raise MirrorError(
                "missing credentials: set MIRROR_ALPACA_API_KEY and MIRROR_ALPACA_API_SECRET"
            )
        if api_key == os.getenv("ALPACA_API_KEY"):
            raise MirrorError("the mirror needs its own paper account, not the platform's keys")
        self.credentials = (api_key, api_secret)
        self._headers = {"APCA-API-KEY-ID": api_key, "APCA-API-SECRET-KEY": api_secret}
        self._session = session if session is not None else requests.Session()
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._backoff = backoff_seconds
        self._sleep = sleep

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        body: Mapping[str, Any] | None = None,
        missing_ok: bool = False,
    ) -> Any:
        reason = ""
        for attempt in range(self._max_retries + 1):
            try:
                response = self._session.request(
                    method,
                    PAPER_URL + path,
                    params=dict(params) if params else None,
                    json=dict(body) if body else None,
                    headers=self._headers,
                    timeout=self._timeout,
                )
            except (requests.ConnectionError, requests.Timeout) as exc:
                reason = f"network error: {exc}"
            else:
                if response.status_code in (200, 201):
                    return response.json()
                if response.status_code == 404 and missing_ok:
                    return None
                if response.status_code not in RETRY_STATUSES:
                    raise BrokerError(response.status_code, response.text[:300])
                reason = f"HTTP {response.status_code}"
            if attempt < self._max_retries:
                self._sleep(self._backoff * 2**attempt)
        raise MirrorError(
            f"Alpaca {method} {path} failed after {self._max_retries + 1} attempts ({reason})"
        )

    def account(self) -> dict[str, Any]:
        return self._request("GET", "/v2/account")

    def positions(self) -> dict[str, float]:
        held = {}
        for item in self._request("GET", "/v2/positions"):
            qty = float(item["qty"])
            held[item["symbol"]] = -abs(qty) if item.get("side") == "short" else qty
        return held

    def open_orders(self) -> list[dict[str, Any]]:
        return self._request("GET", "/v2/orders", params={"status": "open", "limit": 500})

    def order(self, client_order_id: str) -> dict[str, Any] | None:
        return self._request(
            "GET",
            "/v2/orders:by_client_order_id",
            params={"client_order_id": client_order_id},
            missing_ok=True,
        )

    def submit(self, symbol: str, side: str, qty: int, client_order_id: str) -> dict[str, Any]:
        body = {
            "symbol": symbol,
            "qty": str(qty),
            "side": side,
            "type": "market",
            "time_in_force": TIME_IN_FORCE,
            "client_order_id": client_order_id,
        }
        try:
            return self._request("POST", "/v2/orders", body=body)
        except BrokerError as exc:
            # A retried request whose first attempt got through: the id is taken.
            existing = self.order(client_order_id) if exc.status == 422 else None
            if existing is None:
                raise
            return existing


# --- plan ------------------------------------------------------------------------------


def _shares(symbol: str, qty: float) -> int:
    if not float(qty).is_integer():
        raise MirrorError(f"{symbol}: fractional position {qty}, the mirror trades whole shares")
    return int(qty)


def plan(
    positions: Mapping[str, float],
    prices: Mapping[str, float],
    held: Mapping[str, int],
    equity: float,
    band: float = BAND,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Targets per instrument and the orders that reach them, sells first."""
    if not equity > 0:
        raise MirrorError(f"no equity to trade with ({equity})")
    slot = equity / len(positions)
    targets: dict[str, dict[str, Any]] = {}
    orders = []
    for symbol in sorted(positions):
        position, price = float(positions[symbol]), float(prices[symbol])
        if not (math.isfinite(price) and price > 0):
            raise MirrorError(f"{symbol}: no price to size with ({price})")
        target = math.floor(slot * max(position, 0.0) / price)
        have = int(held.get(symbol, 0))
        delta = target - have
        trade = delta != 0 and (target == 0 or have == 0 or abs(delta) * price > band * slot)
        targets[symbol] = {
            "position": position,
            "price": price,
            "target": target,
            "held": have,
            "order": delta if trade else 0,
        }
        if trade:
            orders.append(
                {"symbol": symbol, "side": "buy" if delta > 0 else "sell", "qty": abs(delta)}
            )
    orders.sort(key=lambda order: (order["side"] != "sell", order["symbol"]))
    return targets, orders


def client_order_id(day: dt.date, symbol: str) -> str:
    return f"{CLIENT_PREFIX}-{day.isoformat()}-{symbol}"


def send(broker: Broker, day: dt.date, order: Mapping[str, Any]) -> dict[str, Any]:
    """Send an order unless the broker has it already; a rejection is recorded, not raised."""
    cid = client_order_id(day, order["symbol"])
    item = {**order, "client_order_id": cid}
    try:
        result = broker.order(cid) or broker.submit(
            order["symbol"], order["side"], order["qty"], cid
        )
    except BrokerError as exc:
        return {**item, "id": None, "status": "rejected", "error": str(exc)}
    return {
        **item,
        "id": result.get("id"),
        "status": result.get("status"),
        "submitted_at": result.get("submitted_at"),
    }


# --- reconciliation --------------------------------------------------------------------


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def order_summary(order: Mapping[str, Any]) -> dict[str, Any]:
    summary = {field: order.get(field) for field in ORDER_FIELDS}
    for field in ("qty", "filled_qty", "filled_avg_price"):
        summary[field] = _number(summary[field])
    return summary


def raw_open(source: forward.BarSource, symbol: str, day: dt.date) -> float | None:
    """The open of the day's daily bar without adjustments (the price orders fill at)."""
    bars = source.get_bars(BarRequest(symbol, day.isoformat(), day.isoformat(), adjustment="raw"))
    rows = bars.loc[[timestamp.date() == day for timestamp in bars.index]]
    return _number(rows["open"].iloc[0]) if len(rows) else None


def slippage_bps(side: str, fill: float | None, reference: float | None) -> float | None:
    """The fill against the open in basis points; positive is a cost for both sides."""
    if fill is None or not reference:
        return None
    sign = 1.0 if side == "buy" else -1.0
    return sign * (fill / reference - 1.0) * 1e4


def reconcile(
    previous: Mapping[str, Any], broker: Broker, source: forward.BarSource
) -> list[dict[str, Any]]:
    """The fills of the orders a previous record sent, against the open of its session."""
    day = dt.date.fromisoformat(previous["day"])
    fills = []
    for sent in previous.get("orders", []):
        reference = raw_open(source, sent["symbol"], day)
        item = {
            "client_order_id": sent["client_order_id"],
            "symbol": sent["symbol"],
            "side": sent["side"],
            "qty": sent["qty"],
            "open": reference,
        }
        order = broker.order(sent["client_order_id"]) if sent.get("id") else None
        if order is None:
            item.update(status=sent.get("status"), filled_qty=0.0, filled_avg_price=None)
        else:
            summary = order_summary(order)
            item.update(
                status=summary["status"],
                filled_qty=summary["filled_qty"] or 0.0,
                filled_avg_price=summary["filled_avg_price"],
                filled_at=summary["filled_at"],
            )
        item["slippage_bps"] = slippage_bps(sent["side"], item["filled_avg_price"], reference)
        fills.append(item)
    return fills


def held_mismatch(
    previous: Mapping[str, Any], fills: Sequence[Mapping[str, Any]], held: Mapping[str, int]
) -> dict[str, list[float]]:
    """Positions that differ from the previous holdings plus the fills: [expected, held]."""
    expected = {symbol: float(qty) for symbol, qty in previous["held"].items()}
    for fill in fills:
        signed = fill["filled_qty"] if fill["side"] == "buy" else -fill["filled_qty"]
        expected[fill["symbol"]] = expected.get(fill["symbol"], 0.0) + signed
    symbols = sorted(set(expected) | set(held))
    return {
        symbol: [expected.get(symbol, 0.0), float(held.get(symbol, 0))]
        for symbol in symbols
        if expected.get(symbol, 0.0) != held.get(symbol, 0)
    }


# --- records ---------------------------------------------------------------------------


def verify(mirror: Path, journal: Path, registry_dir: Path) -> int:
    """Check the chain from ``registry.json`` and the journal records the mirror executed."""
    previous = registry.sha256_file(Path(registry_dir) / registry.REGISTRY)
    previous_day = ""
    paths = forward.record_paths(mirror)
    for path in paths:
        record = json.loads(path.read_text())
        if record["day"] != path.stem or record["day"] <= previous_day:
            raise MirrorError(f"{path}: day {record['day']} out of order")
        if record["prev_sha256"] != previous:
            raise MirrorError(f"{path}: the hash chain is broken (a record was changed or removed)")
        executed = record.get("journal")
        if executed:
            source = forward.record_path(journal, dt.date.fromisoformat(executed["day"]))
            if not source.exists() or registry.sha256_file(source) != executed["sha256"]:
                raise MirrorError(f"{path}: journal record {executed['day']} missing or changed")
        previous, previous_day = registry.sha256_file(path), record["day"]
    return len(paths)


def journal_record_for(journal: Path, day: dt.date) -> Path | None:
    """The journal record with the positions for the open of ``day``, if it was written."""
    earlier = [path for path in forward.record_paths(journal) if path.stem < day.isoformat()]
    if not earlier:
        return None
    record = json.loads(earlier[-1].read_text())
    return earlier[-1] if record["for_open_of"] == day.isoformat() else None


def check_account(account: Mapping[str, Any]) -> None:
    if account.get("status") != "ACTIVE":
        raise MirrorError(f"the paper account is {account.get('status')}, not ACTIVE")
    for flag in ("trading_blocked", "account_blocked"):
        if account.get(flag):
            raise MirrorError(f"the paper account is blocked ({flag})")
    if account.get("currency", "USD") != "USD":
        raise MirrorError(f"the paper account is in {account.get('currency')}")


def check_state(
    held: Mapping[str, int],
    open_orders: Sequence[Mapping[str, Any]],
    universe: Sequence[str],
    day: dt.date,
    first: bool,
) -> None:
    """Refuse an account the mirror does not have to itself."""
    own = f"{CLIENT_PREFIX}-{day.isoformat()}-"
    foreign_orders = sorted(
        str(order.get("symbol"))
        for order in open_orders
        if not str(order.get("client_order_id") or "").startswith(own)
    )
    if foreign_orders:
        raise MirrorError(f"open orders the mirror did not send today: {foreign_orders}")
    if first and held:
        raise MirrorError(f"the first run needs an empty paper account, it holds {sorted(held)}")
    foreign = sorted(set(held) - set(universe))
    if foreign:
        raise MirrorError(f"positions outside the universe: {foreign}")
    shorts = sorted(symbol for symbol, qty in held.items() if qty < 0)
    if shorts:
        raise MirrorError(f"short positions in a long-only mirror: {shorts}")


def run(
    registry_dir: Path | str,
    journal: Path | str,
    mirror: Path | str,
    broker: Broker,
    source: forward.BarSource,
    calendar: forward.Calendar,
    strategy: str = DEFAULT_STRATEGY,
    now: pd.Timestamp | None = None,
    dry_run: bool = False,
    progress: Callable[[str], None] = lambda message: None,
) -> dict[str, Any] | None:
    """Reconcile the previous orders and send today's; the record (None: nothing to do)."""
    registry_dir, journal, mirror = Path(registry_dir), Path(journal), Path(mirror)
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now).tz_convert("UTC")
    index = json.loads((registry_dir / registry.REGISTRY).read_text())
    forward.verify(journal, registry_dir)
    paths = forward.record_paths(mirror)
    verify(mirror, journal, registry_dir)

    today = now.tz_convert(forward.EXCHANGE_TZ).date()
    session = next((s for s in calendar.sessions(today, today) if s.day == today), None)
    if session is None:
        progress(f"{today}: no trading session")
        return None
    if forward.record_path(mirror, today).exists():
        progress(f"{today}: already recorded")
        return None

    signal_path = journal_record_for(journal, today)
    signal = json.loads(signal_path.read_text()) if signal_path else None
    if signal is None:
        reason = "no journal record for this open"
    elif signal["catch_up"]:
        reason = "the journal record was written after this open"
    elif now >= session.open - CUTOFF_BEFORE_OPEN:
        reason = "too late for the open"
    else:
        reason = None
    previous = json.loads(paths[-1].read_text()) if paths else None
    if previous is not None and previous["strategy"] != strategy:
        raise MirrorError(f"the mirror trades {previous['strategy']}, not {strategy}")
    if reason and previous is None:
        progress(f"{today}: nothing to mirror yet ({reason})")
        return None

    account = broker.account()
    check_account(account)
    held = {symbol: _shares(symbol, qty) for symbol, qty in sorted(broker.positions().items())}
    check_state(held, broker.open_orders(), index["universe"], today, first=previous is None)
    fills = reconcile(previous, broker, source) if previous else []
    record: dict[str, Any] = {
        "format": FORMAT,
        "day": today.isoformat(),
        "strategy": strategy,
        "computed_at": now.isoformat(timespec="seconds"),
        "image": os.getenv("ATS_IMAGE"),
        "rules": RULES,
        "account": {
            field: _number(account.get(field)) for field in ("last_equity", "equity", "cash")
        },
        "held": held,
        "previous": None,
        "status": "skipped" if reason else "submitted",
        "reason": reason,
        "journal": None,
        "targets": {},
        "orders": [],
        "prev_sha256": (
            registry.sha256_file(paths[-1])
            if paths
            else registry.sha256_file(registry_dir / registry.REGISTRY)
        ),
    }
    if previous:
        record["previous"] = {
            "day": previous["day"],
            "fills": fills,
            "held_mismatch": held_mismatch(previous, fills, held),
        }
    if not reason:
        positions = signal["positions"].get(strategy)
        if positions is None or sorted(positions) != sorted(index["universe"]):
            raise MirrorError(f"the journal has no positions of {strategy} for the universe")
        prices = {symbol: signal["bars"][symbol]["close"] for symbol in positions}
        targets, orders = plan(positions, prices, held, record["account"]["last_equity"] or 0.0)
        record["journal"] = {"day": signal["day"], "sha256": registry.sha256_file(signal_path)}
        record["targets"] = targets
        record["orders"] = orders if dry_run else [send(broker, today, order) for order in orders]

    if dry_run:
        progress(f"{today}: dry run, {len(record['orders'])} orders planned, nothing sent")
        return record
    forward.write_record(mirror, record)
    if reason:
        progress(f"{today}: skipped ({reason})")
    else:
        rejected = sum(order["status"] == "rejected" for order in record["orders"])
        progress(f"{today}: {len(record['orders'])} orders sent, {rejected} rejected")
    return record


def check(registry_dir: Path, journal: Path, mirror: Path, broker: Broker) -> dict[str, Any]:
    """The account and the records, without trading: whether a run could start."""
    account = broker.account()
    check_account(account)
    held = broker.positions()
    orders = broker.open_orders()
    return {
        "account_status": account.get("status"),
        "last_equity": _number(account.get("last_equity")),
        "cash": _number(account.get("cash")),
        "buying_power": _number(account.get("buying_power")),
        "positions": sorted(held),
        "open_orders": len(orders),
        "journal_records": forward.verify(journal, registry_dir),
        "mirror_records": verify(mirror, journal, registry_dir),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m lab.mirror", description=__doc__.split("\n")[0]
    )
    parser.add_argument("command", choices=("run", "verify", "check"))
    parser.add_argument("--registry", required=True, help="directory of the frozen strategies")
    parser.add_argument("--journal", required=True, help="directory of the forward records")
    parser.add_argument("--mirror", required=True, help="directory of the mirror records")
    parser.add_argument("--strategy", default=DEFAULT_STRATEGY, help="frozen strategy to trade")
    parser.add_argument("--dry-run", action="store_true", help="plan the orders, send nothing")
    args = parser.parse_args(argv)
    registry_dir, journal, mirror = Path(args.registry), Path(args.journal), Path(args.mirror)
    if args.command == "verify":
        print(f"{verify(mirror, journal, registry_dir)} records, hash chain intact")
        return 0
    broker = AlpacaPaperBroker()
    if args.command == "check":
        print(json.dumps(check(registry_dir, journal, mirror, broker), indent=1))
        return 0
    key, secret = broker.credentials
    record = run(
        registry_dir,
        journal,
        mirror,
        broker,
        AlpacaBarSource(key, secret),
        forward.AlpacaCalendar(PAPER_URL, key, secret),
        strategy=args.strategy,
        dry_run=args.dry_run,
        progress=lambda message: print(message, flush=True),
    )
    if record is not None and args.dry_run:
        print(json.dumps({"targets": record["targets"], "orders": record["orders"]}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

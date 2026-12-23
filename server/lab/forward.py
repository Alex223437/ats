"""Forward test: the frozen strategies' signals, written every trading day after the close.

For every trading day D, once its daily bar is final (``READY_AFTER`` the close),
``run`` takes the frozen strategies (``lab.registry``) and the last ``HISTORY_BARS``
bars of every instrument up to D, and writes one record ``<journal>/<YYYY>/<D>.json``:

* the target position of every strategy and instrument for the open of the next
  trading day, and the probabilities of the learned strategies,
* per instrument the last bar used and a fingerprint of the bars,
* the registry (name, SHA-256 of ``registry.json``) and the signal-code digest,
* ``prev_sha256``: the SHA-256 of the previous record file; the first record points at
  ``registry.json``. The chain makes a later change of any record detectable (``verify``).

Records are never rewritten. Days that were missed (the server was down) are caught up
in order, each from bars up to its own date only; a record written after the open it
is meant for is marked ``catch_up`` (it could not have been traded). The journal lives in
the ats-forward repository, where every commit timestamps the records. The evaluation
(``lab.engine`` on the recorded positions) is separate and can be repeated.

``compare`` answers whether the forward test trades what a backtest would: it runs the
frozen strategies over the whole history as it stands today and compares every record.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import pandas as pd
import requests

from . import registry
from .data import AlpacaBarSource, BarRequest, frame_fingerprint
from .features import HISTORY_BARS
from .models import ProbabilityStrategy
from .universe import DATA_START

FORMAT = 1
# The prices of a daily bar are final soon after the close, but its volume counts the evening
# session as well (four hours, on short days too). The models were trained on whole volumes,
# so a record waits for the evening to end. SIP data are served 15 minutes late.
PRICES_READY_AFTER = pd.Timedelta(minutes=45)
READY_AFTER = pd.Timedelta(hours=4, minutes=20)
# Calendar days fetched before a trading day: more than HISTORY_BARS trading days.
LOOKBACK_DAYS = 800
EXCHANGE_TZ = "America/New_York"


class ForwardError(RuntimeError):
    """The forward test cannot go on as it is (missing data, a broken journal)."""


@dataclass(frozen=True)
class Session:
    """One trading day with its regular open and close in UTC."""

    day: dt.date
    open: pd.Timestamp
    close: pd.Timestamp


class Calendar(Protocol):
    def sessions(self, start: dt.date, end: dt.date) -> list[Session]: ...


class BarSource(Protocol):
    def get_bars(self, request: BarRequest) -> pd.DataFrame: ...


class AlpacaCalendar:
    """Trading days from Alpaca's trading API (``/v2/calendar``), early closes included."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        api_secret: str | None = None,
        session: Any = None,
        timeout_seconds: float = 30.0,
    ):
        base_url = base_url or os.getenv("ALPACA_BASE_URL") or "https://paper-api.alpaca.markets"
        api_key = api_key or os.getenv("ALPACA_API_KEY")
        api_secret = api_secret or os.getenv("ALPACA_API_SECRET")
        if not api_key or not api_secret:
            raise ForwardError("missing credentials: set ALPACA_API_KEY and ALPACA_API_SECRET")
        self._url = base_url.rstrip("/") + "/v2/calendar"
        self._headers = {"APCA-API-KEY-ID": api_key, "APCA-API-SECRET-KEY": api_secret}
        self._session = session if session is not None else requests.Session()
        self._timeout = timeout_seconds

    def sessions(self, start: dt.date, end: dt.date) -> list[Session]:
        response = self._session.get(
            self._url,
            params={"start": start.isoformat(), "end": end.isoformat()},
            headers=self._headers,
            timeout=self._timeout,
        )
        if response.status_code != 200:
            raise ForwardError(
                f"Alpaca calendar: HTTP {response.status_code} {response.text[:200]}"
            )
        return [parse_session(item) for item in response.json()]


def parse_session(item: Mapping[str, str]) -> Session:
    """A session of Alpaca's calendar ({"date", "open", "close"} in exchange time)."""

    def at(clock: str) -> pd.Timestamp:
        return pd.Timestamp(f"{item['date']} {clock}", tz=EXCHANGE_TZ).tz_convert("UTC")

    return Session(dt.date.fromisoformat(item["date"]), at(item["open"]), at(item["close"]))


# --- journal ---------------------------------------------------------------------------


def record_path(journal: Path, day: dt.date) -> Path:
    return Path(journal) / f"{day:%Y}" / f"{day.isoformat()}.json"


def record_paths(journal: Path) -> list[Path]:
    """All records, oldest first (the file names are ISO dates)."""
    return sorted(Path(journal).glob("[0-9][0-9][0-9][0-9]/*.json"), key=lambda p: p.stem)


def _finite(value: float) -> float | None:
    return value if math.isfinite(value) else None


def write_record(journal: Path, record: Mapping[str, Any]) -> Path:
    """Write a record; an existing record is never replaced."""
    path = record_path(journal, dt.date.fromisoformat(record["day"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(record, indent=1, sort_keys=True, allow_nan=False) + "\n"
    with path.open("x", encoding="utf-8") as handle:  # "x": fails if it exists
        handle.write(text)
    return path


def verify(journal: Path, registry_dir: Path) -> int:
    """Check the hash chain from ``registry.json`` through every record; the count."""
    registry_sha = registry.sha256_file(Path(registry_dir) / registry.REGISTRY)
    previous, previous_day = registry_sha, ""
    paths = record_paths(journal)
    for path in paths:
        record = json.loads(path.read_text())
        if record["day"] != path.stem or record["day"] <= previous_day:
            raise ForwardError(f"{path}: day {record['day']} out of order")
        if record["registry"]["sha256"] != registry_sha:
            raise ForwardError(f"{path}: written for another registry")
        if record["prev_sha256"] != previous:
            raise ForwardError(
                f"{path}: the hash chain is broken (a record was changed or removed)"
            )
        previous, previous_day = registry.sha256_file(path), record["day"]
    return len(paths)


# --- signals ---------------------------------------------------------------------------


def history(source: BarSource, symbol: str, day: dt.date) -> pd.DataFrame:
    """The last HISTORY_BARS bars of a symbol up to ``day``; refuses when ``day`` is missing."""
    start = day - dt.timedelta(days=LOOKBACK_DAYS)
    bars = source.get_bars(BarRequest(symbol, start.isoformat(), day.isoformat()))
    if not len(bars) or bars.index[-1].date() != day:
        last = bars.index[-1].date() if len(bars) else None
        raise ForwardError(f"{symbol}: no bar for {day} yet (last {last})")
    if len(bars) < HISTORY_BARS:
        raise ForwardError(f"{symbol}: {len(bars)} bars, {HISTORY_BARS} needed")
    return bars.iloc[-HISTORY_BARS:]


def signal_record(
    session: Session,
    next_session: Session,
    frozen: Mapping[str, registry.Frozen],
    bars_by_symbol: Mapping[str, pd.DataFrame],
    registry_info: Mapping[str, Any],
    prev_sha256: str,
    now: pd.Timestamp,
) -> dict[str, Any]:
    """The record of one trading day: positions for the next open and what produced them."""
    positions: dict[str, dict[str, float]] = {}
    probabilities: dict[str, dict[str, float | None]] = {}
    for name, item in frozen.items():
        strategy = item.strategy
        positions[name] = {
            symbol: float(strategy.signal(bars).iloc[-1]) for symbol, bars in bars_by_symbol.items()
        }
        if isinstance(strategy, ProbabilityStrategy):
            probabilities[name] = {
                symbol: _finite(float(strategy.probability_up(bars).iloc[-1]))
                for symbol, bars in bars_by_symbol.items()
            }
    return {
        "format": FORMAT,
        "day": session.day.isoformat(),
        "for_open_of": next_session.day.isoformat(),
        "computed_at": now.isoformat(timespec="seconds"),
        "catch_up": bool(now >= next_session.open),
        "registry": dict(registry_info),
        "signal_code": registry.signal_code_fingerprint(),
        "image": os.getenv("ATS_IMAGE"),
        "bars": {
            symbol: {
                "rows": len(bars),
                "first": str(bars.index[0]),
                "last": str(bars.index[-1]),
                "open": float(bars["open"].iloc[-1]),
                "close": float(bars["close"].iloc[-1]),
                "fingerprint": frame_fingerprint(bars),
            }
            for symbol, bars in bars_by_symbol.items()
        },
        "positions": positions,
        "probabilities": probabilities,
        "prev_sha256": prev_sha256,
    }


def run(
    registry_dir: Path | str,
    journal: Path | str,
    source: BarSource,
    calendar: Calendar,
    now: pd.Timestamp | None = None,
    until: dt.date | None = None,
    progress: Callable[[str], None] = lambda message: None,
) -> list[Path]:
    """Write the records of every trading day since the last one whose bar is final."""
    registry_dir, journal = Path(registry_dir), Path(journal)
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now).tz_convert("UTC")
    index = json.loads((registry_dir / registry.REGISTRY).read_text())
    registry_info = {
        "name": registry_dir.name,
        "sha256": registry.sha256_file(registry_dir / registry.REGISTRY),
        "frozen_until": index["frozen_until"],
    }
    paths = record_paths(journal)
    if paths:
        verify(journal, registry_dir)
        first = dt.date.fromisoformat(paths[-1].stem) + dt.timedelta(days=1)
        previous = registry.sha256_file(paths[-1])
    else:
        first = pd.Timestamp(index["frozen_until"]).date() + dt.timedelta(days=1)
        previous = registry_info["sha256"]
    sessions = calendar.sessions(first, now.date() + dt.timedelta(days=14))
    due = [
        (session, sessions[i + 1])
        for i, session in enumerate(sessions[:-1])
        if session.close + READY_AFTER <= now and (until is None or session.day <= until)
    ]
    if not due:
        progress(f"nothing to do: no final trading day after {first - dt.timedelta(days=1)}")
        return []

    frozen = registry.load_registry(registry_dir)
    written = []
    for session, next_session in due:
        bars = {symbol: history(source, symbol, session.day) for symbol in index["universe"]}
        record = signal_record(session, next_session, frozen, bars, registry_info, previous, now)
        path = write_record(journal, record)
        previous = registry.sha256_file(path)
        written.append(path)
        flag = " (catch-up)" if record["catch_up"] else ""
        progress(f"{session.day}: positions for {next_session.day} written{flag}")
    return written


def compare(registry_dir: Path | str, journal: Path | str, source: BarSource) -> dict[str, Any]:
    """Every record against its strategies run over the whole history known today.

    That is how a backtest computes the same days. A difference means that a bar was
    completed or corrected after the record was written, or that a signal depends on more
    than the last ``HISTORY_BARS`` bars.
    """
    registry_dir, journal = Path(registry_dir), Path(journal)
    verify(journal, registry_dir)
    records = [json.loads(path.read_text()) for path in record_paths(journal)]
    if not records:
        raise ForwardError("the journal is empty")
    frozen = registry.load_registry(registry_dir)
    result: dict[str, Any] = {
        name: {"positions": 0, "changed": [], "probability_changes": []} for name in frozen
    }
    for symbol in sorted(records[0]["bars"]):
        bars = source.get_bars(BarRequest(symbol, DATA_START, records[-1]["day"]))
        row = {stamp.date().isoformat(): i for i, stamp in enumerate(bars.index)}
        for name, item in frozen.items():
            signal, found = item.strategy.signal(bars).to_numpy(), result[name]
            learned = isinstance(item.strategy, ProbabilityStrategy)
            chance = item.strategy.probability_up(bars).to_numpy() if learned else None
            for record in records:
                day, seen = record["day"], record["positions"][name][symbol]
                now = float(signal[row[day]])
                found["positions"] += 1
                if seen != now:
                    change = {"day": day, "symbol": symbol, "recorded": seen, "history": now}
                    found["changed"].append(change)
                if chance is not None:
                    before = record["probabilities"][name][symbol]
                    found["probability_changes"].append(
                        math.nan if before is None else abs(before - float(chance[row[day]]))
                    )
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m lab.forward", description=__doc__.split("\n")[0]
    )
    parser.add_argument("command", choices=("run", "verify", "compare"))
    parser.add_argument("--registry", required=True, help="directory of the frozen strategies")
    parser.add_argument("--journal", required=True, help="directory of the daily records")
    parser.add_argument("--until", help="last trading day to write (default: all final ones)")
    args = parser.parse_args(argv)
    if args.command == "verify":
        count = verify(Path(args.journal), Path(args.registry))
        print(f"{count} records, hash chain intact")
        return 0
    if args.command == "compare":
        for name, found in compare(args.registry, args.journal, AlpacaBarSource()).items():
            changes = found["probability_changes"]
            chance = f", probabilities by at most {max(changes):.4f}" if changes else ""
            print(
                f"{name:<14} {found['positions']} positions, "
                f"{len(found['changed'])} differ from the whole history{chance}"
            )
            for change in found["changed"]:
                print("    {day} {symbol}: {recorded:+.0f}, now {history:+.0f}".format(**change))
        return 0
    until = dt.date.fromisoformat(args.until) if args.until else None
    written = run(
        args.registry,
        args.journal,
        AlpacaBarSource(),
        AlpacaCalendar(),
        until=until,
        progress=lambda message: print(message, flush=True),
    )
    print(f"{len(written)} records written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

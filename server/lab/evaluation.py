"""Evaluation of the forward test: what the journal earned and where the account differs.

Two questions, answered from the records of ``lab.forward`` and ``lab.mirror`` and the
daily bars; nothing is re-computed with the models, so it can be repeated at any time.

1. **The journal.** The recorded positions of every frozen strategy go through
   ``lab.engine`` with the costs of the tuning, one account per instrument, and the
   portfolio is the mean of their daily returns, as in ``lab.tuning``. Positions still
   open on the last day stay open (marked at the close). From ``MIN_COMPARISON_DAYS`` on,
   the Sharpe ratios are compared with buy-and-hold (``stats.compare_sharpe``); before
   that only the total return and the drawdown are given.

2. **The gap between the journal and the paper account** of the mirrored strategy. A
   ladder of portfolios leads from one to the other and every rung changes one thing
   (``RUNGS``): long only, no modelled costs, no dividends, the account's whole shares
   and rebalancing rules, the days it did not trade, the quantities really filled, the
   prices really paid, and the value Alpaca reports. The differences of neighbouring
   rungs therefore add up to the whole gap, with nothing left over. The size of an effect
   depends on the order of the rungs; the order is fixed here, before there are results.

The fills and the closing value of a day are in the mirror's next record, so the gap is
known up to the trading day before the last record.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import forward, metrics, mirror, registry, stats
from .data import AlpacaBarSource, BarRequest
from .engine import CostModel, ExecutionConfig, run_backtest
from .tuning import DEFAULT_COSTS

FORMAT = 1
BENCHMARK = "buy_and_hold"
ADJUSTMENTS = ("all", "split", "raw")
# A recorded price that differs by more from today's data is listed as revised.
REVISION_BPS = 1.0
_BPS = 10_000

# Every rung is the one above it with one change; ``effect`` names that change.
RUNGS: tuple[tuple[str, str | None], ...] = (
    ("journal", None),
    ("long_only", "short positions are flat"),
    ("no_costs", "no modelled slippage and borrow fee"),
    ("price_only", "no dividends"),
    ("account_rules", "whole shares sized at the last close, a band instead of daily rebalancing"),
    ("traded_days", "days the mirror did not trade"),
    ("filled_quantities", "partial, rejected and missing fills"),
    ("fill_prices", "fill prices instead of the open"),
    ("reported_value", "the value Alpaca reports instead of closing prices"),
)

Prices = dict[str, dict[str, pd.DataFrame]]  # adjustment -> symbol -> bars, one per day
Trade = tuple[str, float, float]  # symbol, signed quantity, price


class EvaluationError(RuntimeError):
    """The records and the bars do not fit together."""


# --- inputs ----------------------------------------------------------------------------


def load_records(directory: Path) -> list[dict[str, Any]]:
    return [json.loads(path.read_text()) for path in forward.record_paths(directory)]


def final_days(calendar: forward.Calendar, first: dt.date, now: pd.Timestamp) -> list[dt.date]:
    """The trading days from ``first`` on whose prices are final."""
    sessions = calendar.sessions(first, now.tz_convert(forward.EXCHANGE_TZ).date())
    ready = forward.PRICES_READY_AFTER
    return [s.day for s in sessions if s.day >= first and s.close + ready <= now]


def load_prices(
    source: forward.BarSource, universe: Iterable[str], days: Sequence[dt.date]
) -> Prices:
    """Bars of every instrument on exactly ``days``, in the three adjustments needed."""
    prices: Prices = {adjustment: {} for adjustment in ADJUSTMENTS}
    for adjustment in ADJUSTMENTS:
        for symbol in universe:
            request = BarRequest(
                symbol, days[0].isoformat(), days[-1].isoformat(), adjustment=adjustment
            )
            bars = source.get_bars(request)
            found = [stamp.date() for stamp in bars.index]
            if found != list(days):
                wrong = sorted(set(found) ^ set(days))
                raise EvaluationError(f"{symbol}: bars and trading days differ on {wrong[:5]}")
            prices[adjustment][symbol] = bars
    return prices


def split_ratios(prices: Prices, symbol: str) -> np.ndarray:
    """New shares per old share on every day (1 without a split), from two adjustments."""
    factor = prices["split"][symbol]["close"].to_numpy(dtype=float) / prices["raw"][symbol][
        "close"
    ].to_numpy(dtype=float)
    ratios = np.ones(len(factor))
    for i in range(1, len(factor)):
        ratio = factor[i] / factor[i - 1]
        # Adjusted prices are rounded to cents: a real split is far from 1.
        if abs(ratio - 1) > 0.01:
            ratios[i] = float(Fraction(ratio).limit_denominator(100))
    return ratios


# --- the journal through the engine ------------------------------------------------------


@dataclass(frozen=True)
class Portfolio:
    returns: pd.Series  # by day, without the day of the first signal
    exposure: float
    position_changes: int


def journal_portfolio(
    positions: Mapping[dt.date, Mapping[str, float]],
    bars_by_symbol: Mapping[str, pd.DataFrame],
    days: Sequence[dt.date],
    execution: ExecutionConfig,
) -> Portfolio:
    """Recorded positions traded from the open after ``days[0]`` to the close of the last day."""
    execution = replace(execution, close_at_end=False)
    returns, exposure, changes = {}, [], 0
    for symbol, bars in sorted(bars_by_symbol.items()):
        window = bars.loc[[days[0] <= stamp.date() <= days[-1] for stamp in bars.index]]
        # The signal of the last bar would trade at the next open: it is not used.
        values = [float(positions[day][symbol]) for day in days[:-1]] + [0.0]
        result = run_backtest(window, pd.Series(values, index=window.index), execution)
        returns[symbol] = result.returns.to_numpy()[1:]
        held = result.position.to_numpy()
        exposure.append(metrics.exposure(held[1:]))
        changes += int(np.count_nonzero(np.diff(held)))
    index = pd.Index([day.isoformat() for day in days[1:]], name="day")
    portfolio = pd.DataFrame(returns, index=index).mean(axis=1)
    return Portfolio(portfolio, float(np.mean(exposure)), changes)


def describe(portfolio: Portfolio) -> dict[str, Any]:
    """Metrics of one strategy; annualised ones only when there are days to annualise."""
    summary = metrics.summarize_returns(portfolio.returns)
    if len(portfolio.returns) < stats.MIN_COMPARISON_DAYS:
        summary = {key: summary[key] for key in ("total_return", "max_drawdown")}
    return {
        **summary,
        "exposure": portfolio.exposure,
        "position_changes": portfolio.position_changes,
    }


def price_revisions(
    records: Sequence[Mapping[str, Any]], raw: Mapping[str, pd.DataFrame], days: Sequence[dt.date]
) -> list[dict[str, Any]]:
    """Prices the signals were computed from that the data source has changed since.

    Records hold the last bar adjusted as of its own evening, when it is still the raw
    bar; a dividend or split of the next morning shows up here as well.
    """
    row = {day.isoformat(): i for i, day in enumerate(days)}
    revised = []
    for record in records:
        if record["day"] not in row:
            continue
        for symbol, seen in sorted(record["bars"].items()):
            now = raw[symbol].iloc[row[record["day"]]]
            change = {
                field: (float(now[field]) / seen[field] - 1) * _BPS
                for field in ("open", "close")
                if seen.get(field)
            }
            if any(abs(value) > REVISION_BPS for value in change.values()):
                revised.append(
                    {
                        "day": record["day"],
                        "symbol": symbol,
                        **{f"{field}_bps": value for field, value in change.items()},
                    }
                )
    return revised


# --- the ladder from the journal to the account --------------------------------------------


def account_path(
    days: Sequence[dt.date],
    opens_closes: Mapping[str, pd.DataFrame],
    splits: Mapping[str, np.ndarray],
    equity: float,
    cash: float,
    held: Mapping[str, float],
    trades: Callable[[dt.date, Mapping[str, float], float], Iterable[Trade]],
) -> tuple[list[float], float]:
    """Account value at every close, and the final cash, of an account that makes ``trades``.

    ``equity``, ``cash`` and ``held`` are the state before the first open.
    ``trades(day, held, equity)`` gets the holdings before the open and the value at the
    previous close, like the mirror. Shares multiply on the morning of a split.
    """
    shares = {symbol: float(qty) for symbol, qty in held.items()}
    closes = {symbol: bars["close"].to_numpy(dtype=float) for symbol, bars in opens_closes.items()}
    path = []
    for i, day in enumerate(days):
        if i:
            shares = {symbol: qty * splits[symbol][i] for symbol, qty in shares.items()}
        for symbol, qty, price in trades(day, dict(shares), equity):
            cash -= qty * price
            shares[symbol] = shares.get(symbol, 0.0) + qty
        equity = cash + sum(qty * closes[symbol][i] for symbol, qty in shares.items())
        path.append(equity)
    return path, cash


def _fill_quality(fills: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """How completely and at what price the orders were filled."""

    def notional(fill: Mapping[str, Any], qty: str) -> float:
        return float(fill[qty]) * float(fill["open"] or 0.0)

    ordered = sum(notional(fill, "qty") for fill in fills)
    priced = [fill for fill in fills if fill["slippage_bps"] is not None and fill["filled_qty"]]

    def slippage(part: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
        if not part:
            return None
        bps = np.array([fill["slippage_bps"] for fill in part], dtype=float)
        weights = np.array([notional(fill, "filled_qty") for fill in part])
        return {
            "fills": len(part),
            "mean_bps": float(np.average(bps, weights=weights)),
            "median_bps": float(np.median(bps)),
            "worst_bps": float(bps.max()),
        }

    return {
        "orders": len(fills),
        "filled": sum(fill["filled_qty"] == fill["qty"] for fill in fills),
        "partial": sum(0 < fill["filled_qty"] < fill["qty"] for fill in fills),
        "not_filled": sum(not fill["filled_qty"] for fill in fills),
        "filled_share": sum(notional(f, "filled_qty") for f in fills) / ordered
        if ordered
        else None,
        "modelled_slippage_bps": DEFAULT_COSTS.slippage_bps,
        "slippage": slippage(priced),
        "slippage_buy": slippage([fill for fill in priced if fill["side"] == "buy"]),
        "slippage_sell": slippage([fill for fill in priced if fill["side"] == "sell"]),
    }


def rule_changes(mirrored: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The days from which the mirror traded by another rule (``mirror.RULES``)."""
    changes = []
    for earlier, later in zip(mirrored, mirrored[1:], strict=False):
        for name in sorted(set(earlier["rules"]) | set(later["rules"])):
            before, after = earlier["rules"].get(name), later["rules"].get(name)
            if before != after:
                changes.append(
                    {"day": later["day"], "rule": name, "before": before, "after": after}
                )
    return changes


def gap(
    journal: Sequence[Mapping[str, Any]],
    mirrored: Sequence[Mapping[str, Any]],
    prices: Prices,
    days: Sequence[dt.date],
    costs: CostModel = DEFAULT_COSTS,
) -> dict[str, Any]:
    """The effects between the journal of the mirrored strategy and the paper account."""
    first, last = (dt.date.fromisoformat(mirrored[i]["day"]) for i in (0, -1))
    span = [day for day in days if first <= day < last]
    if not span:
        raise EvaluationError("the gap needs a mirror record after the first traded day")
    start = days.index(span[0])
    if start == 0:
        raise EvaluationError(f"no trading day before {span[0]}, the first signal is missing")
    window = days[start - 1 : start + len(span)]

    strategy = mirrored[0]["strategy"]
    signals = {dt.date.fromisoformat(r["day"]): r for r in journal}
    positions = {day: signals[day]["positions"][strategy] for day in window[:-1]}
    records = {dt.date.fromisoformat(r["day"]): r for r in mirrored}
    fills = {
        dt.date.fromisoformat(r["previous"]["day"]): r["previous"]["fills"]
        for r in mirrored
        if r["previous"]
    }
    account = mirrored[0]["account"]
    capital, cash0, held0 = (
        float(account["last_equity"]),
        float(account["cash"]),
        mirrored[0]["held"],
    )

    levels: dict[str, list[float | None]] = {}

    # 1. In the engine: the same positions, one simplification at a time.
    def engine(name: str, adjustment: str, model: CostModel, allow_short: bool) -> None:
        execution = ExecutionConfig(costs=model, allow_short=allow_short)
        portfolio = journal_portfolio(positions, prices[adjustment], window, execution)
        levels[name] = list((1 + portfolio.returns).cumprod())

    engine("journal", "all", costs, True)
    engine("long_only", "all", costs, False)
    engine("no_costs", "all", CostModel(), False)
    engine("price_only", "split", CostModel(), False)

    # 2. In one account of whole shares, at raw prices.
    rows = slice(start, start + len(span))
    raw = {symbol: bars.iloc[rows] for symbol, bars in prices["raw"].items()}
    splits = {symbol: split_ratios(prices, symbol)[rows] for symbol in raw}
    row = {day: i for i, day in enumerate(span)}
    before = dict(zip(window[1:], window[:-1], strict=True))

    def open_price(symbol: str, day: dt.date) -> float:
        return float(raw[symbol]["open"].iloc[row[day]])

    def planned(day: dt.date, held: Mapping[str, float], equity: float) -> list[Trade]:
        signal = signals[before[day]]
        closes = {symbol: signal["bars"][symbol]["close"] for symbol in raw}
        whole = {symbol: int(qty) for symbol, qty in held.items()}
        _, orders = mirror.plan(positions[before[day]], closes, whole, equity)
        return [
            (
                o["symbol"],
                o["qty"] if o["side"] == "buy" else -o["qty"],
                open_price(o["symbol"], day),
            )
            for o in orders
        ]

    def traded(day: dt.date) -> bool:
        return day in records and records[day]["status"] == "submitted"

    def filled(
        price_of: Callable[[Mapping[str, Any], dt.date], float],
    ) -> Callable[..., list[Trade]]:
        return lambda day, held, equity: [
            (f["symbol"], f["filled_qty"] * (1 if f["side"] == "buy" else -1), price_of(f, day))
            for f in fills.get(day, [])
            if f["filled_qty"]
        ]

    def simulate(name: str, trades: Callable[..., Iterable[Trade]]) -> float:
        path, cash = account_path(span, raw, splits, capital, cash0, held0, trades)
        levels[name] = [value / capital for value in path]
        return cash

    simulate("account_rules", planned)
    simulate("traded_days", lambda day, held, eq: planned(day, held, eq) if traded(day) else [])
    simulate("filled_quantities", filled(lambda fill, day: open_price(fill["symbol"], day)))
    cash = simulate("fill_prices", filled(lambda fill, day: float(fill["filled_avg_price"])))

    # 3. What Alpaca reports: the value at a close is in the record of the next trading day.
    levels["reported_value"] = [
        records[day]["account"]["last_equity"] / capital if day in records else None
        for day in [*span[1:], last]
    ]

    ends = [levels[name][-1] for name, _ in RUNGS]
    effects = [
        {"rung": name, "change": change, "effect_bps": (end - previous) * _BPS}
        for (name, change), previous, end in zip(RUNGS[1:], ends, ends[1:], strict=False)
    ]
    daily = pd.DataFrame(levels, index=[day.isoformat() for day in span], dtype=float)
    previous_level = daily.shift(1)
    previous_level.iloc[0] = 1.0
    moves = daily / previous_level - 1
    known = moves["reported_value"].notna()
    difference = (moves["reported_value"] - moves["journal"])[known]
    done = [fill for day in span for fill in fills.get(day, [])]
    # An order that waits for the auction and one that waits for the market are not one sample.
    by_order: dict[str, list[Mapping[str, Any]]] = {}
    for day in span:
        if fills.get(day):
            by_order.setdefault(records[day]["rules"]["order"], []).extend(fills[day])
    closing = mirrored[-1]
    return {
        "strategy": strategy,
        "first_day": span[0].isoformat(),
        "last_day": span[-1].isoformat(),
        "days": len(span),
        "capital": capital,
        "journal_return": ends[0] - 1,
        "account_return": ends[-1] - 1,
        "gap_bps": (ends[-1] - ends[0]) * _BPS,
        "effects": effects,
        "tracking_error": (
            float(difference.std(ddof=1) * math.sqrt(metrics.TRADING_DAYS_PER_YEAR))
            if len(difference) >= stats.MIN_COMPARISON_DAYS
            else None
        ),
        "fills": _fill_quality(done),
        "fills_by_order": {order: _fill_quality(part) for order, part in by_order.items()},
        "rule_changes": rule_changes(mirrored),
        # Cash Alpaca has beyond the fills: dividends, interest or fees, if it books any.
        "other_cash": float(closing["account"]["cash"]) - cash,
        "days_not_traded": [
            {
                "day": day.isoformat(),
                "reason": records[day]["reason"] if day in records else "no mirror record",
            }
            for day in span
            if not traded(day)
        ],
        "held_mismatch": {
            r["previous"]["day"]: r["previous"]["held_mismatch"]
            for r in mirrored
            if r["previous"] and r["previous"]["held_mismatch"]
        },
        "splits": [
            {"day": day.isoformat(), "symbol": symbol, "ratio": float(ratios[i])}
            for symbol, ratios in sorted(splits.items())
            for i, day in enumerate(span)
            if i and ratios[i] != 1
        ],
        "levels": {
            "days": list(daily.index),
            **{name: levels[name] for name, _ in RUNGS},
        },
    }


# --- evaluation ----------------------------------------------------------------------------


def evaluate(
    registry_dir: Path | str,
    journal_dir: Path | str,
    mirror_dir: Path | str | None,
    source: forward.BarSource,
    calendar: forward.Calendar,
    now: pd.Timestamp | None = None,
    costs: CostModel = DEFAULT_COSTS,
    reps: int = stats.DEFAULT_REPS,
    seed: int = stats.DEFAULT_SEED,
) -> dict[str, Any]:
    """Results of every frozen strategy since the first record, and the gap to the account."""
    registry_dir, journal_dir = Path(registry_dir), Path(journal_dir)
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now).tz_convert("UTC")
    forward.verify(journal_dir, registry_dir)
    journal = load_records(journal_dir)
    if not journal:
        raise EvaluationError("the journal is empty")
    mirrored: list[dict[str, Any]] = []
    if mirror_dir is not None:
        mirror.verify(Path(mirror_dir), journal_dir, registry_dir)
        mirrored = load_records(Path(mirror_dir))

    recorded = {dt.date.fromisoformat(record["day"]): record for record in journal}
    first, until = min(recorded), dt.date.fromisoformat(journal[-1]["for_open_of"])
    days = [day for day in final_days(calendar, first, now) if day <= until]
    if len(days) < 2:
        raise EvaluationError(f"no final trading day after the first record ({first})")
    missing = [day.isoformat() for day in days[:-1] if day not in recorded]
    if missing:
        raise EvaluationError(f"no journal record for {missing[:5]}")

    universe = sorted(journal[0]["bars"])
    prices = load_prices(source, universe, days)
    execution = ExecutionConfig(costs=costs)
    portfolios = {
        name: journal_portfolio(
            {day: recorded[day]["positions"][name] for day in days[:-1]},
            prices["all"],
            days,
            execution,
        )
        for name in journal[0]["positions"]
    }
    returns = pd.DataFrame({name: p.returns for name, p in portfolios.items()})

    enough = len(returns) >= stats.MIN_COMPARISON_DAYS
    account_gap, reason = None, None
    if len(mirrored) < 2:
        reason = "the fills and the value of a traded day are in the next mirror record"
    else:
        account_gap = gap(journal, mirrored, prices, days, costs)
    return stats.strict_json(
        {
            "format": FORMAT,
            "registry": journal[0]["registry"],
            "records": {
                "journal": len(journal),
                "journal_last": journal[-1]["day"],
                "catch_up": [record["day"] for record in journal if record["catch_up"]],
                "images": sorted({str(record["image"]) for record in journal}),
                "mirror": len(mirrored),
                "mirror_last": mirrored[-1]["day"] if mirrored else None,
            },
            "first_day": days[1].isoformat(),
            "last_day": days[-1].isoformat(),
            "days": len(returns),
            "costs": {
                "commission_bps": costs.commission_bps,
                "slippage_bps": costs.slippage_bps,
                "borrow_bps_per_year": costs.borrow_bps_per_year,
            },
            "strategies": {name: describe(p) for name, p in portfolios.items()},
            "comparison": (
                stats.compare_sharpe(returns, BENCHMARK, reps=reps, seed=seed) if enough else None
            ),
            "comparison_from_days": stats.MIN_COMPARISON_DAYS,
            "price_revisions": price_revisions(journal, prices["raw"], days),
            "gap": account_gap,
            "gap_missing": reason,
            "returns": {
                "days": list(returns.index),
                **{name: list(returns[name]) for name in returns},
            },
        }
    )


def summary(result: Mapping[str, Any]) -> str:
    """The result as text for the terminal and the log."""

    def pct(value: float | None) -> str:
        return "     -" if value is None else f"{value * 100:+6.2f}%"

    records = result["records"]
    lines = [
        f"Forward test {result['first_day']} to {result['last_day']}: {result['days']} trading "
        f"days, {records['journal']} journal records ({len(records['catch_up'])} caught up), "
        f"{records['mirror']} mirror records",
        "",
        f"{'strategy':<16}{'return':>9}{'max DD':>9}{'exposure':>10}{'Sharpe':>8}{'p (Holm)':>10}",
    ]
    compared = (result["comparison"] or {}).get("strategies", {})
    for name, item in result["strategies"].items():
        sharpe = item.get("sharpe")
        p = (compared.get(name) or {}).get("p_holm")
        lines.append(
            f"{name:<16}{pct(item['total_return']):>9}{pct(item['max_drawdown']):>9}"
            f"{item['exposure'] * 100:>9.0f}%"
            f"{'-' if sharpe is None else format(sharpe, '.2f'):>8}"
            f"{'-' if p is None else format(p, '.3f'):>10}"
        )
    if result["comparison"] is None:
        lines.append(
            f"Sharpe ratios and tests from {result['comparison_from_days']} days on "
            f"({result['days']} now)."
        )
    if result["price_revisions"]:
        lines.append(f"{len(result['price_revisions'])} recorded bars were revised since.")
    lines.append("")
    item = result["gap"]
    if item is None:
        lines.append(f"Journal and account: not yet, {result['gap_missing']}.")
        return "\n".join(lines)
    lines += [
        f"Journal and account of {item['strategy']}, {item['first_day']} to {item['last_day']} "
        f"({item['days']} days), in bps of the starting capital:",
        f"  {'journal':<20}{pct(item['journal_return']):>9}",
        *(f"  {e['rung']:<20}{e['effect_bps']:>+9.1f}  {e['change']}" for e in item["effects"]),
        f"  {'account':<20}{pct(item['account_return']):>9}  gap {item['gap_bps']:+.1f} bps",
    ]
    lines += [
        f"  from {c['day']} {c['rule']}: {c['after']} (before: {c['before']})"
        for c in item["rule_changes"]
    ]
    for order, fills in item["fills_by_order"].items():
        slippage = fills["slippage"]
        paid = (
            f"; slippage {slippage['mean_bps']:+.1f} bps "
            f"(modelled {fills['modelled_slippage_bps']:.0f})"
            if slippage
            else ""
        )
        lines.append(
            f"  {order}: {fills['orders']} orders, {fills['filled']} filled, "
            f"{fills['partial']} partial, {fills['not_filled']} not filled{paid}"
        )
    if item["days_not_traded"]:
        lines.append(f"  not traded: {', '.join(d['day'] for d in item['days_not_traded'])}")
    if item["held_mismatch"]:
        lines.append(f"  holdings differ from the fills on {', '.join(item['held_mismatch'])}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m lab.evaluation", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--registry", required=True, help="directory of the frozen strategies")
    parser.add_argument("--journal", required=True, help="directory of the forward records")
    parser.add_argument("--mirror", help="directory of the mirror records")
    parser.add_argument("--reps", type=int, default=stats.DEFAULT_REPS)
    parser.add_argument("--out", help="output JSON, never overwritten (default: only the text)")
    args = parser.parse_args(argv)
    out = Path(args.out) if args.out else None
    if out is not None and out.exists():
        raise SystemExit(f"{out} exists; results are never overwritten")
    try:
        result = evaluate(
            args.registry,
            args.journal,
            args.mirror,
            AlpacaBarSource(),
            forward.AlpacaCalendar(),
            reps=args.reps,
        )
    except EvaluationError as exc:
        raise SystemExit(str(exc)) from exc
    if out is not None:
        result = {
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "code": registry.sha256_file(Path(__file__))[:16],
            **result,
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=1, allow_nan=False) + "\n")
    print(summary(result))
    if out is not None:
        print(f"\nwritten {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Strategy selection by the user's risk preferences (prototype for point 6 of the thesis).

The candidates are strategies that could be traded as they are: buy-and-hold, the rules
and the walk-forward selection of each model family of a walk-forward report, with their
out-of-sample daily returns on its evaluation span. A risk profile says how much the
user can bear:

* ``max_drawdown``: the largest fall from a peak the user accepts (0.20 = 20 %);
* ``horizon_years``: how long the money stays invested;
* ``confidence``: how sure the user wants to be that the drawdown stays within the
  limit over that horizon;
* ``max_volatility`` (optional): a cap on the annual volatility.

Method:

1. Horizon paths: a stationary block bootstrap of the evaluation span (Politis & Romano
   1994) with blocks of a month on average, long enough to keep calm and turbulent
   stretches together (the block length of Politis & White is optimal for the mean, not
   for drawdowns). Every path is as long as the horizon, and all candidates share the
   resampled days, so their dependence stays.
2. Allocation: a candidate is held with a share w of the capital, the rest in cash
   (rebalanced daily, cash earning nothing). Its allocation is the largest w on a grid of
   5 % whose drawdown over the horizon stays within the limit on at least ``confidence``
   of the paths and whose annual volatility w * sigma is within the cap.
3. Choice: the candidate with the highest median horizon return at its allocation. Under
   one risk budget a strategy with more return per unit of risk carries more capital, so
   the user's own limit decides how return and risk are traded off.
4. Simplicity: unless the choice ends above buy-and-hold (each at its allocation) on at
   least ``edge_confidence`` of the paths, buy-and-hold is recommended and the choice is
   the alternative: without a reliable edge the simplest strategy, without model risk,
   wins. If no candidate can be held, or none gains in the median, the answer is cash.

Reported per candidate: the metrics of the evaluation span (``lab.metrics``, plus the
daily CVaR at 95 %), the allocation, the median and the 5 % and 95 % quantiles of the
horizon return, the probability of a loss and of a drawdown beyond the limit, how often
it is the best of the held candidates on a path and how often it ends above
buy-and-hold. Drawdowns of the profile and of the paths are positive fractions; the
metrics block keeps the sign of ``lab.metrics`` (a negative maximum drawdown).
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import metrics
from .stats import _clean, stationary_indices

FORMAT = 1
DEFAULT_BENCHMARK = "buy_and_hold"
DEFAULT_BLOCK = 21.0
DEFAULT_REPS = 5_000
DEFAULT_SEED = 20261221
GRID = tuple(round(0.05 * i, 2) for i in range(21))


class SelectionError(ValueError):
    """The inputs do not allow a selection."""


@dataclass(frozen=True)
class RiskProfile:
    """What the user can bear: drawdown limit, horizon, confidence, volatility cap."""

    max_drawdown: float
    horizon_years: float = 3.0
    confidence: float = 0.9
    max_volatility: float | None = None
    edge_confidence: float = 0.9

    def __post_init__(self):
        if not 0 < self.max_drawdown < 1:
            raise SelectionError("max_drawdown is a fraction between 0 and 1, e.g. 0.2")
        if not 0 < self.horizon_years <= 30:
            raise SelectionError("horizon_years is between 0 and 30")
        if not 0.5 <= self.confidence < 1:
            raise SelectionError("confidence is at least 0.5 and below 1")
        if self.max_volatility is not None and self.max_volatility <= 0:
            raise SelectionError("max_volatility is positive")
        if not 0.5 <= self.edge_confidence <= 1:
            raise SelectionError("edge_confidence is between 0.5 and 1")


PRESETS = {
    "conservative": RiskProfile(max_drawdown=0.10, horizon_years=3, confidence=0.9),
    "balanced": RiskProfile(max_drawdown=0.20, horizon_years=3, confidence=0.9),
    "aggressive": RiskProfile(max_drawdown=0.35, horizon_years=5, confidence=0.8),
}


def max_drawdowns(paths: np.ndarray) -> np.ndarray:
    """Largest fall from a peak of each row of compounded returns, a positive fraction.

    The starting capital counts as the first peak.
    """
    wealth = np.cumprod(1.0 + paths, axis=1)
    peaks = np.maximum.accumulate(np.maximum(wealth, 1.0), axis=1)
    return 1.0 - (wealth / peaks).min(axis=1)


def cvar(returns: np.ndarray, level: float = 0.95) -> float:
    """Mean of the returns at or below their (1 - level) quantile (negative for losses)."""
    returns = np.asarray(returns, dtype=float)
    tail = returns[returns <= np.quantile(returns, 1 - level)]
    return float(tail.mean())


def _allocation(paths: np.ndarray, sigma: float, profile: RiskProfile) -> tuple[float, np.ndarray]:
    """The largest share on the grid within the drawdown and volatility limits."""
    for w in reversed(GRID[1:]):
        if profile.max_volatility is not None and w * sigma > profile.max_volatility + 1e-12:
            continue
        drawdowns = max_drawdowns(w * paths)
        if (drawdowns <= profile.max_drawdown).mean() >= profile.confidence:
            return w, drawdowns
    return 0.0, np.zeros(paths.shape[0])


def select(
    returns: pd.DataFrame,
    profile: RiskProfile,
    benchmark: str = DEFAULT_BENCHMARK,
    block: float = DEFAULT_BLOCK,
    reps: int = DEFAULT_REPS,
    seed: int = DEFAULT_SEED,
    periods_per_year: int = 252,
) -> dict[str, Any]:
    """Allocations, horizon outcomes and the recommendation for one risk profile."""
    if benchmark not in returns.columns:
        raise SelectionError(f"no benchmark column {benchmark!r}")
    if returns.isna().any().any():
        raise SelectionError("the returns have missing values")
    if len(returns) < 2 * block:
        raise SelectionError("too few days for the bootstrap")
    names = [str(c) for c in returns.columns]
    values = returns.to_numpy(dtype=float)
    t, k = values.shape
    horizon = max(1, round(profile.horizon_years * periods_per_year))
    indices = stationary_indices(t, block, reps, np.random.default_rng(seed), length=horizon)
    sigma = values.std(axis=0, ddof=1) * math.sqrt(periods_per_year)

    allocations = np.zeros(k)
    finals = np.zeros((reps, k))
    drawdowns = np.zeros((reps, k))
    for j in range(k):
        paths = values[:, j][indices]
        allocations[j], drawdowns[:, j] = _allocation(paths, sigma[j], profile)
        finals[:, j] = np.prod(1.0 + allocations[j] * paths, axis=1) - 1.0

    median = np.median(finals, axis=0)
    held = [j for j in range(k) if allocations[j] > 0]
    best_share = np.zeros(k)
    if held:
        winners = np.asarray(held)[np.argmax(finals[:, held], axis=1)]
        best_share = np.bincount(winners, minlength=k) / reps
    b = names.index(benchmark)
    beats = (finals > finals[:, [b]]).mean(axis=0)

    candidates = []
    for j, name in enumerate(names):
        evaluation = metrics.summarize_returns(values[:, j], periods_per_year)
        evaluation["cvar_95"] = cvar(values[:, j])
        candidates.append(
            {
                "name": name,
                "evaluation": evaluation,
                "allocation": float(allocations[j]),
                "volatility_at_allocation": float(allocations[j] * sigma[j]),
                "horizon_return": {
                    "median": float(median[j]),
                    "p05": float(np.quantile(finals[:, j], 0.05)),
                    "p95": float(np.quantile(finals[:, j], 0.95)),
                },
                "annualized_median": float((1 + median[j]) ** (1 / profile.horizon_years) - 1),
                "probability_of_loss": float((finals[:, j] < 0).mean()),
                "drawdown": {
                    "median": float(np.median(drawdowns[:, j])),
                    "p90": float(np.quantile(drawdowns[:, j], 0.9)),
                    "probability_beyond_limit": float(
                        (drawdowns[:, j] > profile.max_drawdown).mean()
                    ),
                },
                "best_on_paths": float(best_share[j]),
                "beats_benchmark": None if j == b else float(beats[j]),
            }
        )

    return {
        "format": FORMAT,
        "profile": dataclasses.asdict(profile),
        "method": {
            "benchmark": benchmark,
            "bootstrap": "stationary (Politis & Romano 1994), shared days",
            "block_length": block,
            "reps": reps,
            "seed": seed,
            "horizon_days": horizon,
            "allocation_grid": list(GRID),
            "cash_return": 0.0,
            "rebalancing": "daily",
        },
        "days": t,
        "candidates": candidates,
        "recommendation": _recommend(names, allocations, median, beats, b, held, profile),
    }


def _recommend(names, allocations, median, beats, b, held, profile) -> dict[str, Any]:
    def entry(j: int | None, reason: str, alternative: int | None = None) -> dict[str, Any]:
        return {
            "strategy": "cash" if j is None else names[j],
            "allocation": 0.0 if j is None else float(allocations[j]),
            "reason": reason,
            "alternative": None if alternative is None else names[alternative],
            "edge_over_benchmark": None if alternative is None else float(beats[alternative]),
        }

    if not held:
        return entry(None, "nothing_fits")
    choice = max(held, key=lambda j: (median[j], -j))
    if median[choice] <= 0:
        return entry(None, "no_gain")
    if choice == b:
        return entry(b, "benchmark_best")
    if allocations[b] > 0 and beats[choice] < profile.edge_confidence:
        return entry(b, "no_reliable_edge", alternative=choice)
    result = entry(choice, "best")
    result["edge_over_benchmark"] = float(beats[choice])
    return result


def as_json(result: Mapping[str, Any]) -> dict[str, Any]:
    """The result as strict JSON values (NaN and infinities as null)."""
    return _clean(dict(result))


REASONS = {
    "best": "the best median outcome, ahead of buy-and-hold on enough paths",
    "benchmark_best": "buy-and-hold itself has the best median outcome",
    "no_reliable_edge": "the best candidate does not beat buy-and-hold reliably enough",
    "nothing_fits": "no candidate stays within the drawdown limit, even at 5 %",
    "no_gain": "no candidate gains in the median within the limits",
}


def candidates_of(report: Mapping[str, Any], returns: pd.DataFrame) -> pd.DataFrame:
    """The tradable strategies of a walk-forward report on its evaluation span."""
    span = report.get("evaluation")
    if report.get("kind") != "walk-forward" or not span:
        raise SelectionError("selection needs out-of-sample returns: a walk-forward report")
    names = [r["name"] for r in report["references"]] + list(report["selected"].values())
    missing = sorted(set(names) - set(returns.columns))
    if missing:
        raise SelectionError(f"returns without columns {missing}")
    first, last = pd.Timestamp(span["first"]), pd.Timestamp(span["last"])
    frame = returns.loc[(returns.index >= first) & (returns.index <= last), names]
    if len(frame) != span.get("days", len(frame)):
        raise SelectionError("the returns do not cover the evaluation span of the report")
    return frame


# --- command line -----------------------------------------------------------------------


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:+.1f}%"


def summary(result: Mapping[str, Any]) -> str:
    p = result["profile"]
    cap = "" if p["max_volatility"] is None else f", volatility at most {p['max_volatility']:.0%}"
    lines = [
        f"drawdown at most {p['max_drawdown']:.0%} over {p['horizon_years']:g} years with "
        f"{p['confidence']:.0%} confidence{cap}; {result['days']} days, "
        f"{result['method']['reps']} paths, blocks of {result['method']['block_length']:g} days",
        f"{'strategy':<24}{'share':>7}{'median':>9}{'5 %':>9}{'p loss':>8}{'p DD>':>7}"
        f"{'best':>7}{'>B&H':>7}",
    ]
    for c in result["candidates"]:
        beats = c["beats_benchmark"]
        lines.append(
            f"{c['name']:<24}{c['allocation']:>7.0%}{_pct(c['horizon_return']['median']):>9}"
            f"{_pct(c['horizon_return']['p05']):>9}{c['probability_of_loss']:>8.2f}"
            f"{c['drawdown']['probability_beyond_limit']:>7.2f}{c['best_on_paths']:>7.2f}"
            f"{'—' if beats is None else f'{beats:.2f}':>7}"
        )
    r = result["recommendation"]
    line = f"recommendation: {r['strategy']} at {r['allocation']:.0%} ({REASONS[r['reason']]})"
    if r["alternative"]:
        line += f"; alternative {r['alternative']}, above buy-and-hold on "
        line += f"{r['edge_over_benchmark']:.0%} of the paths"
    lines.append(line)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m lab.selection", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--report", required=True, help="walk-forward report JSON")
    parser.add_argument("--returns", help="default: the returns file named in the report")
    parser.add_argument("--profile", choices=sorted(PRESETS), help="a preset risk profile")
    parser.add_argument("--max-drawdown", type=float, help="e.g. 0.2 for 20 %%")
    parser.add_argument("--horizon", type=float, help="years")
    parser.add_argument("--confidence", type=float)
    parser.add_argument("--max-volatility", type=float)
    parser.add_argument("--edge", type=float, help="edge confidence over buy-and-hold")
    parser.add_argument("--block", type=float, default=DEFAULT_BLOCK)
    parser.add_argument("--reps", type=int, default=DEFAULT_REPS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out", help="write the result as JSON (never overwritten)")
    args = parser.parse_args(argv)

    base = PRESETS[args.profile] if args.profile else None
    if base is None and args.max_drawdown is None:
        parser.error("give --profile or --max-drawdown")
    changes = {
        key: value
        for key, value in {
            "max_drawdown": args.max_drawdown,
            "horizon_years": args.horizon,
            "confidence": args.confidence,
            "max_volatility": args.max_volatility,
            "edge_confidence": args.edge,
        }.items()
        if value is not None
    }
    profile = dataclasses.replace(base, **changes) if base else RiskProfile(**changes)

    report_path = Path(args.report)
    report = json.loads(report_path.read_text())
    returns_path = (
        Path(args.returns)
        if args.returns
        else report_path.with_name(report["returns_file"]["name"])
    )
    digest = hashlib.sha256(returns_path.read_bytes()).hexdigest()
    if not digest.startswith(report["returns_file"]["sha256"]):
        raise SystemExit(f"{returns_path} is not the returns file of {report_path}")
    out = Path(args.out) if args.out else None
    if out is not None and out.exists():
        raise SystemExit(f"{out} exists: results are never overwritten")

    frame = candidates_of(report, pd.read_parquet(returns_path))
    result = select(
        frame,
        profile,
        block=args.block,
        reps=args.reps,
        seed=args.seed,
        periods_per_year=int(report["execution"]["periods_per_year"]),
    )
    result = {
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "code": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16],
        "source": {
            "report": report_path.name,
            "report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest(),
            "returns_sha256": digest,
            "evaluation": report["evaluation"],
        },
        **result,
    }
    print(summary(result))
    if out is not None:
        out.write_text(json.dumps(_clean(result), indent=2, allow_nan=False))
        print(f"written {out}")
    return 0


__all__ = [
    "DEFAULT_BLOCK",
    "PRESETS",
    "REASONS",
    "RiskProfile",
    "SelectionError",
    "as_json",
    "candidates_of",
    "cvar",
    "main",
    "max_drawdowns",
    "select",
    "summary",
]


if __name__ == "__main__":
    raise SystemExit(main())

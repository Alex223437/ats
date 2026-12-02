"""Hyper-parameter selection on a validation period, before the strategies are frozen.

Protocol (thesis methodology: tuning only on training and validation windows):

1. Bars of the universe from ``start`` to ``valid_end``.
2. Every candidate model is fitted on the bars up to ``train_end`` – ``training_set``
   uses nothing after it, the purge of the label horizon included.
3. Its signals are evaluated on the validation period ``(train_end, valid_end]`` through
   ``lab.engine`` with the cost model, each instrument as a separate account with the
   same capital. Features may use earlier bars (that is past information); positions
   exist only in the validation period.
4. Objective: Sharpe ratio of the equal-weight portfolio of these accounts (the mean of
   their daily returns, rebalanced daily).
5. Every trial is kept: the number of trials and the spread of their Sharpe ratios
   enter the multiple-testing correction (Deflated Sharpe ratio) later.
6. Per model family the best trial is selected; it is refitted on all bars up to the
   freeze date before the forward test.

Rules (buy-and-hold, SMA crossover) are evaluated on the same period as references.
Entry threshold and short side only change how probabilities map to positions, so one
fit serves all their combinations.
"""

from __future__ import annotations

import dataclasses
import hashlib
import itertools
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import metrics, models
from .data import frame_fingerprint
from .engine import CostModel, ExecutionConfig, run_backtest

# Defaults of the thesis experiment (documented in lab/README.md).
DEFAULT_COSTS = CostModel(commission_bps=0.0, slippage_bps=5.0, borrow_bps_per_year=100.0)
DEFAULT_GRID: dict[str, dict[str, Sequence[Any]]] = {
    "logreg": {"C": (0.01, 0.1, 1.0)},
    "gboost": {"max_depth": (2, 3), "learning_rate": (0.03, 0.1), "max_iter": (100, 300)},
}
DEFAULT_HORIZONS: tuple[int, ...] = (1, 5)
DEFAULT_ENTRIES: tuple[float, ...] = (0.50, 0.52, 0.55)
DEFAULT_SHORT: tuple[bool, ...] = (False, True)

FACTORIES: dict[str, Callable[..., models.ClassifierStrategy]] = {
    "logreg": models.logistic_regression,
    "gboost": models.gradient_boosting,
}


@dataclass
class Trial:
    family: str
    params: dict[str, Any]
    horizon: int
    entry: float
    allow_short: bool
    portfolio: dict[str, float]
    per_symbol_sharpe: dict[str, float]
    mean_exposure: float
    trades: int
    label: str = field(init=False)

    def __post_init__(self) -> None:
        params = ",".join(f"{k}={v}" for k, v in sorted(self.params.items()))
        side = "ls" if self.allow_short else "long"
        self.label = f"{self.family}[{params}] h={self.horizon} entry={self.entry} {side}"

    @property
    def sharpe(self) -> float:
        return self.portfolio["sharpe"]


def _ts(value: pd.Timestamp | str) -> pd.Timestamp:
    ts = pd.Timestamp(value)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def _end_of_day(value: pd.Timestamp | str) -> pd.Timestamp:
    """A plain date means the whole day (bars are stamped at the session start in UTC)."""
    ts = _ts(value)
    return ts + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1) if ts == ts.normalize() else ts


def evaluate_signals(
    bars_by_symbol: Mapping[str, pd.DataFrame],
    signals: Mapping[str, pd.Series],
    train_end: pd.Timestamp,
    valid_end: pd.Timestamp,
    execution: ExecutionConfig,
) -> tuple[dict[str, float], dict[str, float], float, int]:
    """Portfolio metrics, per-symbol Sharpe, mean exposure and trades on the validation period."""
    returns, sharpe, exposure, trades = {}, {}, [], 0
    for symbol, bars in sorted(bars_by_symbol.items()):
        window = (bars.index > train_end) & (bars.index <= valid_end)
        if window.sum() < 2:
            continue
        result = run_backtest(bars[window], signals[symbol][window], execution)
        returns[symbol] = result.returns
        sharpe[symbol] = metrics.sharpe_ratio(result.returns, execution.periods_per_year)
        exposure.append(metrics.exposure(result.position))
        trades += len(result.trades)
    if not returns:
        raise ValueError("no validation bars")
    portfolio = pd.DataFrame(returns).fillna(0.0).mean(axis=1)
    summary = metrics.summarize_returns(portfolio, execution.periods_per_year)
    return summary, sharpe, float(np.mean(exposure)), trades


def _grid(params: Mapping[str, Sequence[Any]]) -> list[dict[str, Any]]:
    keys = sorted(params)
    return [
        dict(zip(keys, values, strict=True))
        for values in itertools.product(*(params[k] for k in keys))
    ]


def run_tuning(
    bars_by_symbol: Mapping[str, pd.DataFrame],
    train_end: pd.Timestamp | str,
    valid_end: pd.Timestamp | str,
    grid: Mapping[str, Mapping[str, Sequence[Any]]] = DEFAULT_GRID,
    horizons: Sequence[int] = DEFAULT_HORIZONS,
    entries: Sequence[float] = DEFAULT_ENTRIES,
    short_sides: Sequence[bool] = DEFAULT_SHORT,
    costs: CostModel = DEFAULT_COSTS,
    progress: Callable[[str], None] = lambda message: None,
) -> dict[str, Any]:
    """Fit and evaluate every candidate; return the full report (JSON-serialisable)."""
    train_end, valid_end = _end_of_day(train_end), _end_of_day(valid_end)
    if not train_end < valid_end:
        raise ValueError("train_end must be before valid_end")
    bars_by_symbol = {s: b.loc[b.index <= valid_end] for s, b in bars_by_symbol.items()}
    execution = ExecutionConfig(costs=costs)

    references = []
    for rule in (models.BuyAndHold(), models.SmaCrossover(50, 200)):
        signals = {s: rule.signal(b) for s, b in bars_by_symbol.items()}
        portfolio, per_symbol, exposure, trades = evaluate_signals(
            bars_by_symbol, signals, train_end, valid_end, execution
        )
        references.append(
            {
                "name": rule.name,
                "portfolio": portfolio,
                "per_symbol_sharpe": per_symbol,
                "mean_exposure": exposure,
                "trades": trades,
            }
        )

    trials: list[Trial] = []
    for family, params_grid in grid.items():
        for params, horizon in itertools.product(_grid(params_grid), horizons):
            strategy = FACTORIES[family](**params, horizon=horizon)
            strategy.fit(bars_by_symbol, end=train_end)
            probabilities = {s: strategy.probability_up(b) for s, b in bars_by_symbol.items()}
            for entry, allow_short in itertools.product(entries, short_sides):
                signals = {}
                for symbol, p in probabilities.items():
                    position = np.where(p >= entry, 1.0, 0.0)
                    if allow_short:
                        position = np.where(p <= 1 - entry, -1.0, position)
                    signals[symbol] = pd.Series(position, index=p.index)
                portfolio, per_symbol, exposure, trades = evaluate_signals(
                    bars_by_symbol, signals, train_end, valid_end, execution
                )
                trial = Trial(
                    family,
                    params,
                    horizon,
                    entry,
                    allow_short,
                    portfolio,
                    per_symbol,
                    exposure,
                    trades,
                )
                trials.append(trial)
                progress(f"{trial.label}: Sharpe {trial.sharpe:.3f}")

    sharpes = [t.sharpe for t in trials if not math.isnan(t.sharpe)]
    selected = {}
    for family in grid:
        candidates = [t for t in trials if t.family == family and not math.isnan(t.sharpe)]
        if candidates:
            selected[family] = max(candidates, key=lambda t: t.sharpe).label

    return {
        "periods": {"train_end": str(train_end), "valid_end": str(valid_end)},
        "execution": {
            "initial_capital": execution.initial_capital,
            "costs": dataclasses.asdict(costs),
            "periods_per_year": execution.periods_per_year,
        },
        "objective": "Sharpe ratio of the equal-weight portfolio of the symbol accounts",
        "data": {
            symbol: {
                "rows": len(b),
                "first": str(b.index[0]),
                "last": str(b.index[-1]),
                "fingerprint": frame_fingerprint(b),
            }
            for symbol, b in sorted(bars_by_symbol.items())
            if len(b)
        },
        "references": references,
        "trials": [
            {
                "label": t.label,
                "family": t.family,
                "params": t.params,
                "horizon": t.horizon,
                "entry": t.entry,
                "allow_short": t.allow_short,
                "portfolio": t.portfolio,
                "per_symbol_sharpe": t.per_symbol_sharpe,
                "mean_exposure": t.mean_exposure,
                "trades": t.trades,
            }
            for t in trials
        ],
        "n_trials": len(trials),
        "trial_sharpe_std": float(np.std(sharpes, ddof=1)) if len(sharpes) > 1 else math.nan,
        "selected": selected,
    }


def code_fingerprint(root: Path | None = None) -> str:
    """Digest of the lab sources that produced a result (no git inside the image)."""
    root = root or Path(__file__).parent
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.py")):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


__all__ = [
    "DEFAULT_COSTS",
    "DEFAULT_ENTRIES",
    "DEFAULT_GRID",
    "DEFAULT_HORIZONS",
    "DEFAULT_SHORT",
    "Trial",
    "code_fingerprint",
    "evaluate_signals",
    "run_tuning",
]

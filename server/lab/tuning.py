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
   enter the multiple-testing correction (Deflated Sharpe ratio) later, the daily
   portfolio returns of all trials the bootstrap and data-snooping tests.
6. Per model family the best trial is selected; it is refitted on all bars up to the
   freeze date before the forward test.

Families: regularised logistic regression and gradient-boosted trees on the feature
vector of the decision bar (``lab.models``), the CNN-LSTM network on a window of past
bars (``lab.neural``). Every fit is recorded with its duration and, for the network, the
training history (loss and stopping loss per epoch and seed). Networks are trained in a
fresh process each (``ISOLATED_FAMILIES``): TensorFlow keeps part of the memory of every
network it has trained, so a single process would grow with every fit.

Rules (``models.rules()``: buy-and-hold, SMA crossover, time-series momentum, RSI
reversion) are evaluated on the same period as references.
Entry threshold and short side only change how probabilities map to positions, so one
fit serves all their combinations.
"""

from __future__ import annotations

import dataclasses
import hashlib
import itertools
import math
import multiprocessing
import time
from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import metrics, models, neural
from .data import frame_fingerprint
from .engine import CostModel, ExecutionConfig, run_backtest

# Defaults of the thesis experiment (documented in lab/README.md).
DEFAULT_COSTS = CostModel(commission_bps=0.0, slippage_bps=5.0, borrow_bps_per_year=100.0)
DEFAULT_GRID: dict[str, dict[str, Sequence[Any]]] = {
    "logreg": {"C": (0.01, 0.1, 1.0)},
    "gboost": {"max_depth": (2, 3), "learning_rate": (0.03, 0.1), "max_iter": (100, 300)},
    # Other network parameters: defaults of lab.neural.CnnLstmStrategy (three seeds).
    "cnn_lstm": {"window": (30, 60), "units": (16, 32)},
}
DEFAULT_HORIZONS: tuple[int, ...] = (1, 5)
DEFAULT_ENTRIES: tuple[float, ...] = (0.50, 0.52, 0.55)
DEFAULT_SHORT: tuple[bool, ...] = (False, True)

FACTORIES: dict[str, Callable[..., models.ProbabilityStrategy]] = {
    "logreg": models.logistic_regression,
    "gboost": models.gradient_boosting,
    "cnn_lstm": neural.cnn_lstm,
}
# Fitted in a fresh (spawned) process: TensorFlow retains ~20 MB of every network it has
# trained in the process, a finished process returns everything. Every fit also starts
# from the same state, independent of the fits before it.
ISOLATED_FAMILIES: frozenset[str] = frozenset({"cnn_lstm"})


@dataclass
class Evaluation:
    """Signals of all instruments evaluated on the validation period."""

    portfolio: dict[str, float]  # metrics of the equal-weight portfolio
    returns: pd.Series  # its daily returns
    per_symbol_sharpe: dict[str, float]
    mean_exposure: float
    trades: int


def _fit_label(family: str, params: Mapping[str, Any], horizon: int) -> str:
    params = ",".join(f"{k}={v}" for k, v in sorted(params.items()))
    return f"{family}[{params}] h={horizon}"


@dataclass
class Trial:
    family: str
    params: dict[str, Any]
    horizon: int
    entry: float
    allow_short: bool
    evaluation: Evaluation = field(repr=False)
    label: str = field(init=False)

    def __post_init__(self) -> None:
        side = "ls" if self.allow_short else "long"
        fit = _fit_label(self.family, self.params, self.horizon)
        self.label = f"{fit} entry={self.entry} {side}"

    @property
    def sharpe(self) -> float:
        return self.evaluation.portfolio["sharpe"]

    def record(self) -> dict[str, Any]:
        e = self.evaluation
        return {
            "label": self.label,
            "family": self.family,
            "params": self.params,
            "horizon": self.horizon,
            "entry": self.entry,
            "allow_short": self.allow_short,
            "portfolio": e.portfolio,
            "per_symbol_sharpe": e.per_symbol_sharpe,
            "mean_exposure": e.mean_exposure,
            "trades": e.trades,
        }


def _ts(value: pd.Timestamp | str) -> pd.Timestamp:
    ts = pd.Timestamp(value)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def end_of_day(value: pd.Timestamp | str) -> pd.Timestamp:
    """A plain date means the whole day (bars are stamped at the session start in UTC)."""
    ts = _ts(value)
    return ts + pd.Timedelta(days=1) - pd.Timedelta(microseconds=1) if ts == ts.normalize() else ts


def evaluate_signals(
    bars_by_symbol: Mapping[str, pd.DataFrame],
    signals: Mapping[str, pd.Series],
    train_end: pd.Timestamp,
    valid_end: pd.Timestamp,
    execution: ExecutionConfig,
) -> Evaluation:
    """Portfolio metrics and returns, per-symbol Sharpe, exposure and trades on validation."""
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
    return Evaluation(summary, portfolio, sharpe, float(np.mean(exposure)), trades)


def trial_signals(
    probabilities: Mapping[str, pd.Series], entry: float, allow_short: bool
) -> dict[str, pd.Series]:
    """Positions of one trial: long at ``p >= entry``, short at ``p <= 1 - entry`` if allowed.

    A missing probability (warm-up) means no position.
    """
    signals = {}
    for symbol, p in probabilities.items():
        position = np.where(p >= entry, 1.0, 0.0)
        if allow_short:
            position = np.where(p <= 1 - entry, -1.0, position)
        signals[symbol] = pd.Series(position, index=p.index)
    return signals


def fit_candidate(
    family: str,
    params: Mapping[str, Any],
    horizon: int,
    bars_by_symbol: Mapping[str, pd.DataFrame],
    train_end: pd.Timestamp,
) -> tuple[dict[str, Any], dict[str, pd.Series]]:
    """Fit one candidate on the bars up to ``train_end``: its record and probabilities."""
    started = time.perf_counter()
    strategy = FACTORIES[family](**params, horizon=horizon)
    strategy.fit(bars_by_symbol, end=train_end)
    probabilities = {s: strategy.probability_up(b) for s, b in bars_by_symbol.items()}
    record = {
        "label": _fit_label(family, params, horizon),
        "family": family,
        "seconds": round(time.perf_counter() - started, 1),
        **strategy.fit_info(),
        "model": strategy.describe(),
    }
    return record, probabilities


def _fit_in_fresh_process(*args: Any) -> tuple[dict[str, Any], dict[str, pd.Series]]:
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=1, mp_context=context) as pool:
        return pool.submit(fit_candidate, *args).result()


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
    isolated: Collection[str] = ISOLATED_FAMILIES,
) -> dict[str, Any]:
    """Fit and evaluate every candidate; return the full report.

    The report is JSON-serialisable except ``returns``: a DataFrame of the daily
    portfolio returns on the validation period, one column per reference and trial
    (``lab.tune`` writes it as Parquet next to the JSON).

    Families in ``isolated`` are fitted in a spawned process, which imports the main
    module again: a script calling this needs ``if __name__ == "__main__":``.
    """
    train_end, valid_end = end_of_day(train_end), end_of_day(valid_end)
    if not train_end < valid_end:
        raise ValueError("train_end must be before valid_end")
    bars_by_symbol = {s: b.loc[b.index <= valid_end] for s, b in bars_by_symbol.items()}
    execution = ExecutionConfig(costs=costs)

    references, returns = [], {}
    for rule in models.rules():
        signals = {s: rule.signal(b) for s, b in bars_by_symbol.items()}
        e = evaluate_signals(bars_by_symbol, signals, train_end, valid_end, execution)
        references.append(
            {
                "name": rule.name,
                "portfolio": e.portfolio,
                "per_symbol_sharpe": e.per_symbol_sharpe,
                "mean_exposure": e.mean_exposure,
                "trades": e.trades,
            }
        )
        returns[rule.name] = e.returns

    trials: list[Trial] = []
    fits: list[dict[str, Any]] = []
    for family, params_grid in grid.items():
        for params, horizon in itertools.product(_grid(params_grid), horizons):
            fit = _fit_in_fresh_process if family in isolated else fit_candidate
            record, probabilities = fit(family, params, horizon, bars_by_symbol, train_end)
            fits.append(record)
            progress(f"fit {record['label']}: {record['seconds']:.0f} s")
            for entry, allow_short in itertools.product(entries, short_sides):
                signals = trial_signals(probabilities, entry, allow_short)
                e = evaluate_signals(bars_by_symbol, signals, train_end, valid_end, execution)
                trial = Trial(family, params, horizon, entry, allow_short, e)
                trials.append(trial)
                returns[trial.label] = e.returns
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
        "fits": fits,
        "trials": [t.record() for t in trials],
        "n_trials": len(trials),
        "trial_sharpe_std": float(np.std(sharpes, ddof=1)) if len(sharpes) > 1 else math.nan,
        "selected": selected,
        "returns": pd.DataFrame(returns),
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
    "Evaluation",
    "FACTORIES",
    "ISOLATED_FAMILIES",
    "Trial",
    "code_fingerprint",
    "end_of_day",
    "evaluate_signals",
    "fit_candidate",
    "run_tuning",
    "trial_signals",
]

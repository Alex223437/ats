"""Walk-forward evaluation: every candidate refitted each year and judged on later data only.

Protocol (thesis methodology: the tuning of ``lab.tuning`` repeated without hindsight):

1. Folds are calendar years from ``first_year`` to the year of ``end``. In fold Y every
   candidate of the tuning grid (family, parameters, horizon) is fitted on the bars up
   to the end of Y-1, an expanding window from the data start; ``training_set`` drops
   the rows whose label reaches past that cutoff (the purge of the label horizon).
   Training always precedes the test year, so no embargo is needed: an embargo guards
   cross-validation, where training data can follow the test data. The probabilities
   of the decision bars of Y come from the bars up to the end of Y (features look only
   backwards).
2. The out-of-sample probabilities of the folds are stitched, and every trial (entry
   threshold, short side) is evaluated once over the whole span through ``lab.engine``
   with the cost model of the tuning, each instrument a separate account, equal-weight
   portfolio. A position change at a fold boundary pays its costs like any other.
3. Selection: at the start of every year from ``first_year + min_history`` on, per
   family the trial with the best Sharpe ratio of its out-of-sample returns over all
   previous years is chosen, and its signals of that year are traded. The stitched
   choice is one strategy per family (``<family> walk-forward``): the selection of the
   tuning (best validation Sharpe per family, then the refit) repeated every year with
   past data only.
4. The rules are evaluated over the same span.
5. The evaluation span starts with the first selected year: there ``lab.stats``
   compares the selections, the rules and every trial with buy-and-hold.

Every fit is recorded per fold. Networks are fitted in a fresh process each, as in the
tuning. A cache directory keeps the out-of-sample probabilities of every finished fit
(keyed by the code, the candidate, the fold and the data it saw), so an interrupted run
continues where it stopped and a run with more families reuses the fits it shares.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import itertools
import json
import math
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import metrics, models
from .data import AlpacaBarSource, BarRequest, CachedBarSource, frame_fingerprint
from .engine import CostModel, ExecutionConfig
from .tuning import (
    DEFAULT_COSTS,
    DEFAULT_ENTRIES,
    DEFAULT_GRID,
    DEFAULT_HORIZONS,
    DEFAULT_SHORT,
    ISOLATED_FAMILIES,
    Evaluation,
    Trial,
    _fit_in_fresh_process,
    _fit_label,
    _grid,
    code_fingerprint,
    end_of_day,
    evaluate_signals,
    fit_candidate,
    trial_signals,
)
from .universe import DATA_START, UNIVERSE

DEFAULT_FIRST_YEAR = 2018
DEFAULT_MIN_HISTORY = 2
SELECTION_RULE = (
    "per family the best Sharpe ratio of the out-of-sample returns of all previous years"
)


@dataclass(frozen=True)
class Fold:
    """One test year: fitted on the bars up to ``train_end``, decides in the bars after it.

    The decision bars of the fold are ``(train_end, test_end]``.
    """

    year: int
    train_end: pd.Timestamp
    test_end: pd.Timestamp

    def decisions(self, index: pd.Index) -> np.ndarray:
        return np.asarray((index > self.train_end) & (index <= self.test_end))

    def record(self, index: pd.Index) -> dict[str, Any]:
        return {
            "year": self.year,
            "train_end": str(self.train_end),
            "test_end": str(self.test_end),
            "decision_bars": int(self.decisions(index).sum()),
        }


def yearly_folds(first_year: int, end: pd.Timestamp | str) -> list[Fold]:
    """Calendar years from ``first_year`` to the year of ``end`` (the last one up to ``end``)."""
    end = end_of_day(end)
    if first_year > end.year:
        raise ValueError("first_year is after end")
    return [
        Fold(year, end_of_day(f"{year - 1}-12-31"), min(end_of_day(f"{year}-12-31"), end))
        for year in range(first_year, end.year + 1)
    ]


class FitCache:
    """Out-of-sample probabilities of finished fits on disk: Parquet, then the JSON record."""

    def __init__(self, directory: Path | str | None):
        self.directory = Path(directory) if directory else None
        if self.directory is not None:
            self.directory.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def key(
        code: str,
        family: str,
        params: Mapping[str, Any],
        horizon: int,
        fold: Fold,
        data: Mapping[str, str],
    ) -> str:
        payload = {
            "code": code,
            "family": family,
            "params": dict(params),
            "horizon": horizon,
            "fold": [fold.year, str(fold.train_end), str(fold.test_end)],
            "data": dict(sorted(data.items())),
        }
        text = json.dumps(payload, sort_keys=True, default=str)
        return hashlib.sha256(text.encode()).hexdigest()[:24]

    def load(self, key: str) -> tuple[dict[str, Any], dict[str, pd.Series]] | None:
        if self.directory is None:
            return None
        record, frame = self.directory / f"{key}.json", self.directory / f"{key}.parquet"
        if not (record.exists() and frame.exists()):
            return None
        long = pd.read_parquet(frame)["p"]
        probabilities = {
            str(symbol): part.droplevel("symbol").rename(None)
            for symbol, part in long.groupby(level="symbol", sort=True)
        }
        return json.loads(record.read_text()), probabilities

    def store(self, key: str, record: Mapping[str, Any], probabilities: Mapping[str, pd.Series]):
        if self.directory is None:
            return
        long = pd.concat(
            {symbol: p.rename_axis("timestamp") for symbol, p in sorted(probabilities.items())},
            names=["symbol", "timestamp"],
        )
        long.rename("p").to_frame().to_parquet(self.directory / f"{key}.parquet")
        # The record is written last: a fit counts as cached only when both files exist.
        (self.directory / f"{key}.json").write_text(json.dumps(_clean(record), allow_nan=False))


def _clean(value: Any) -> Any:
    """JSON without NaN: NaN and infinities become null."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value]
    return value


def out_of_sample_probabilities(
    bars_by_symbol: Mapping[str, pd.DataFrame],
    folds: Sequence[Fold],
    grid: Mapping[str, Mapping[str, Sequence[Any]]] = DEFAULT_GRID,
    horizons: Sequence[int] = DEFAULT_HORIZONS,
    cache: FitCache | None = None,
    progress: Callable[[str], None] = lambda message: None,
    isolated: Collection[str] = ISOLATED_FAMILIES,
) -> tuple[list[dict[str, Any]], dict[str, tuple[str, dict[str, Any], int]], dict]:
    """Fit every candidate in every fold; stitch the probabilities of the decision bars.

    Returns the fit records, the candidates by fit label and, per fit label and symbol,
    the probabilities of all out-of-sample decision bars.
    """
    cache = cache or FitCache(None)
    code = code_fingerprint()
    fits: list[dict[str, Any]] = []
    candidates: dict[str, tuple[str, dict[str, Any], int]] = {}
    parts: dict[str, dict[str, list[pd.Series]]] = {}
    for fold in folds:
        visible = {s: b.loc[b.index <= fold.test_end] for s, b in bars_by_symbol.items()}
        visible = {s: b for s, b in visible.items() if len(b)}
        data = {s: frame_fingerprint(b) for s, b in visible.items()}
        for family, params_grid in grid.items():
            for params, horizon in itertools.product(_grid(params_grid), horizons):
                label = _fit_label(family, params, horizon)
                key = FitCache.key(code, family, params, horizon, fold, data)
                cached = cache.load(key)
                if cached is None:
                    fit = _fit_in_fresh_process if family in isolated else fit_candidate
                    try:
                        record, probabilities = fit(
                            family, params, horizon, visible, fold.train_end
                        )
                    except ValueError as exc:
                        raise ValueError(f"fold {fold.year}, {label}: {exc}") from exc
                    probabilities = {
                        s: p[fold.decisions(p.index)] for s, p in probabilities.items()
                    }
                    # The record as JSON gives it, the same whether fitted or cached.
                    record = json.loads(json.dumps(_clean(record), allow_nan=False))
                    cache.store(key, record, probabilities)
                else:
                    record, probabilities = cached
                fits.append({"year": fold.year, **record})
                candidates[label] = (family, dict(params), horizon)
                for symbol, p in probabilities.items():
                    parts.setdefault(label, {}).setdefault(symbol, []).append(p)
                source = "cache" if cached is not None else f"{record['seconds']:.0f} s"
                progress(f"{fold.year} fit {label}: {source}")
    stitched = {
        label: {symbol: pd.concat(series).sort_index() for symbol, series in by_symbol.items()}
        for label, by_symbol in parts.items()
    }
    return fits, candidates, stitched


def choose(
    returns: pd.DataFrame,
    families: Mapping[str, Sequence[str]],
    folds: Sequence[Fold],
    min_history: int,
    periods_per_year: int,
) -> dict[str, list[dict[str, Any]]]:
    """Per family and year the trial with the best Sharpe ratio of all earlier returns.

    ``returns`` are the out-of-sample returns of the trials; the choice for the fold of
    year Y sees only the rows up to the end of Y-1. Of equal ratios the first trial (grid
    order) wins; a trial without a Sharpe ratio (it never traded) cannot be chosen.
    """
    choices: dict[str, list[dict[str, Any]]] = {}
    for family, labels in families.items():
        rows = []
        for fold in folds[min_history:]:
            past = returns.loc[returns.index <= fold.train_end, list(labels)]
            ratios = {
                label: metrics.sharpe_ratio(past[label], periods_per_year) for label in labels
            }
            finite = {label: r for label, r in ratios.items() if math.isfinite(r)}
            if not finite:
                raise ValueError(f"{family}: no trial has a Sharpe ratio before {fold.year}")
            best = max(finite, key=finite.__getitem__)
            rows.append(
                {
                    "year": fold.year,
                    "label": best,
                    "history_sharpe": finite[best],
                    "history_days": len(past),
                }
            )
        choices[family] = rows
    return choices


def stitch(
    signals_by_label: Mapping[str, Mapping[str, pd.Series]],
    choices: Sequence[Mapping[str, Any]],
    folds: Sequence[Fold],
    bars_by_symbol: Mapping[str, pd.DataFrame],
) -> dict[str, pd.Series]:
    """Signals of a selection: in the fold of every choice those of the chosen trial."""
    by_year = {fold.year: fold for fold in folds}
    stitched = {}
    for symbol, bars in bars_by_symbol.items():
        signal = pd.Series(0.0, index=bars.index)
        for choice in choices:
            decisions = by_year[choice["year"]].decisions(bars.index)
            chosen = signals_by_label[choice["label"]][symbol]
            signal[decisions] = chosen.reindex(bars.index[decisions]).fillna(0.0).to_numpy()
        stitched[symbol] = signal
    return stitched


def _full(
    signals: Mapping[str, pd.Series], bars_by_symbol: Mapping[str, pd.DataFrame]
) -> dict[str, pd.Series]:
    """Signals on every bar of the instrument: no position outside the decision bars."""
    return {
        symbol: signals[symbol].reindex(bars.index).fillna(0.0)
        if symbol in signals
        else pd.Series(0.0, index=bars.index)
        for symbol, bars in bars_by_symbol.items()
    }


def _per_year(returns: pd.Series, periods_per_year: int) -> dict[str, dict[str, float]]:
    out = {}
    for year, part in returns.groupby(returns.index.year):
        out[str(year)] = {
            "sharpe": metrics.sharpe_ratio(part, periods_per_year),
            "return": float((1 + part).prod() - 1),
        }
    return out


def run_walk_forward(
    bars_by_symbol: Mapping[str, pd.DataFrame],
    end: pd.Timestamp | str,
    first_year: int = DEFAULT_FIRST_YEAR,
    min_history: int = DEFAULT_MIN_HISTORY,
    grid: Mapping[str, Mapping[str, Sequence[Any]]] = DEFAULT_GRID,
    horizons: Sequence[int] = DEFAULT_HORIZONS,
    entries: Sequence[float] = DEFAULT_ENTRIES,
    short_sides: Sequence[bool] = DEFAULT_SHORT,
    costs: CostModel = DEFAULT_COSTS,
    cache: Path | str | None = None,
    progress: Callable[[str], None] = lambda message: None,
    isolated: Collection[str] = ISOLATED_FAMILIES,
) -> dict[str, Any]:
    """Refit, stitch, select and evaluate; return the report.

    The report is JSON-serialisable except ``returns``: a DataFrame of the daily
    portfolio returns, one column per reference and trial over the whole out-of-sample
    span and per selection from its first year (missing before). ``evaluation`` names
    the span the statistical tests use.

    Families in ``isolated`` are fitted in a spawned process, which imports the main
    module again: a script calling this needs ``if __name__ == "__main__":``.
    """
    if min_history < 1:
        raise ValueError("min_history must be at least one year")
    end = end_of_day(end)
    bars_by_symbol = {s: b.loc[b.index <= end] for s, b in bars_by_symbol.items()}
    index = pd.DatetimeIndex(sorted(set().union(*(b.index for b in bars_by_symbol.values()))))
    folds = [fold for fold in yearly_folds(first_year, end) if fold.decisions(index).any()]
    if len(folds) <= min_history:
        raise ValueError("no year is left to select for after min_history")
    execution = ExecutionConfig(costs=costs)
    periods = execution.periods_per_year
    start = folds[0].train_end

    fits, candidates, probabilities = out_of_sample_probabilities(
        bars_by_symbol, folds, grid, horizons, FitCache(cache), progress, isolated
    )

    references, evaluations, returns = [], {}, {}
    for rule in models.rules():
        signals = {s: rule.signal(b) for s, b in bars_by_symbol.items()}
        evaluations[rule.name] = evaluate_signals(bars_by_symbol, signals, start, end, execution)
        returns[rule.name] = evaluations[rule.name].returns
        references.append(rule.name)

    trials: list[Trial] = []
    trial_of: dict[str, tuple[str, float, bool]] = {}
    for label, (family, params, horizon) in candidates.items():
        for entry, allow_short in itertools.product(entries, short_sides):
            signals = _full(trial_signals(probabilities[label], entry, allow_short), bars_by_symbol)
            e = evaluate_signals(bars_by_symbol, signals, start, end, execution)
            trial = Trial(family, params, horizon, entry, allow_short, e)
            trials.append(trial)
            trial_of[trial.label] = (label, entry, allow_short)
            returns[trial.label] = e.returns
            progress(f"{trial.label}: out-of-sample Sharpe {trial.sharpe:.3f}")

    families = {family: [t.label for t in trials if t.family == family] for family in grid}
    families = {family: labels for family, labels in families.items() if labels}
    trial_returns = pd.DataFrame({t.label: returns[t.label] for t in trials})
    choices = choose(trial_returns, families, folds, min_history, periods)

    selected, selections = {}, {}
    first_selected = folds[min_history]
    for family, rows in choices.items():
        chosen = {}
        for row in rows:
            fit_label, entry, allow_short = trial_of[row["label"]]
            chosen[row["label"]] = trial_signals(probabilities[fit_label], entry, allow_short)
        signals = stitch(chosen, rows, folds, bars_by_symbol)
        name = f"{family} walk-forward"
        e = evaluate_signals(bars_by_symbol, signals, first_selected.train_end, end, execution)
        selections[name] = (family, e)
        selected[family] = name
        returns[name] = e.returns
        progress(f"{name}: Sharpe {e.portfolio['sharpe']:.3f}")

    frame = pd.DataFrame(returns)
    first = frame[list(selected.values())].dropna().index[0]
    last = frame.index[-1]
    days = int(((frame.index >= first) & (frame.index <= last)).sum())

    def summary(series: pd.Series) -> dict[str, float]:
        """Metrics on the evaluation span."""
        series = series.dropna()
        return metrics.summarize_returns(
            series[(series.index >= first) & (series.index <= last)], periods
        )

    evaluated = [summary(trial_returns[t.label])["sharpe"] for t in trials]
    evaluated = [s for s in evaluated if not math.isnan(s)]
    return {
        "kind": "walk-forward",
        "periods": {"first_year": first_year, "end": str(end)},
        "folds": [fold.record(index) for fold in folds],
        "selection": {
            "kind": "walk-forward",
            "rule": SELECTION_RULE,
            "min_history_years": min_history,
            "first_year": first_selected.year,
        },
        "evaluation": {"first": str(first), "last": str(last), "days": days},
        "execution": {
            "initial_capital": execution.initial_capital,
            "costs": dataclasses.asdict(costs),
            "periods_per_year": periods,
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
        "references": [
            _reference(name, evaluations[name], summary, periods) for name in references
        ],
        "fits": fits,
        "trials": [_trial(t, summary, periods) for t in trials],
        "n_trials": len(trials),
        "trial_sharpe_std": float(np.std(evaluated, ddof=1)) if len(evaluated) > 1 else math.nan,
        "choices": choices,
        "selected": selected,
        "selections": [
            {
                "name": name,
                "family": family,
                "portfolio": summary(e.returns),
                "per_year": _per_year(e.returns, periods),
                "mean_exposure": e.mean_exposure,
                "trades": e.trades,
            }
            for name, (family, e) in selections.items()
        ],
        "returns": frame,
    }


def _reference(
    name: str, e: Evaluation, summary: Callable[[pd.Series], dict], periods: int
) -> dict[str, Any]:
    return {
        "name": name,
        "portfolio": summary(e.returns),
        "out_of_sample": e.portfolio,
        "per_year": _per_year(e.returns, periods),
        "mean_exposure": e.mean_exposure,
        "trades": e.trades,
    }


def _trial(trial: Trial, summary: Callable[[pd.Series], dict], periods: int) -> dict[str, Any]:
    e = trial.evaluation
    return {
        "label": trial.label,
        "family": trial.family,
        "params": trial.params,
        "horizon": trial.horizon,
        "entry": trial.entry,
        "allow_short": trial.allow_short,
        "portfolio": summary(e.returns),
        "out_of_sample": e.portfolio,
        "per_year_sharpe": {y: v["sharpe"] for y, v in _per_year(e.returns, periods).items()},
        "mean_exposure": e.mean_exposure,
        "trades": e.trades,
    }


__all__ = [
    "DEFAULT_FIRST_YEAR",
    "DEFAULT_MIN_HISTORY",
    "FitCache",
    "Fold",
    "SELECTION_RULE",
    "choose",
    "main",
    "out_of_sample_probabilities",
    "run_walk_forward",
    "stitch",
    "yearly_folds",
]


# --- command line -----------------------------------------------------------------------


def _fmt(value: float | None, spec: str = "6.2f") -> str:
    width = int(spec.split(".")[0])
    return "—".rjust(width) if value is None else format(value, spec)


def _summary(report: Mapping[str, Any]) -> str:
    span = report["evaluation"]
    folds = report["folds"]
    lines = [
        f"folds {folds[0]['year']}..{folds[-1]['year']}, selection from "
        f"{report['selection']['first_year']}; evaluation {span['first'][:10]} .. "
        f"{span['last'][:10]} ({span['days']} days)",
        f"{'':<26}{'Sharpe':>7}{'CAGR':>9}{'MaxDD':>9}",
    ]
    rows = [(r["name"], r) for r in report["references"]]
    rows += [(s["name"], s) for s in report["selections"]]
    for name, r in rows:
        p = r["portfolio"]
        lines.append(
            f"{name:<26}{_fmt(p['sharpe'], '7.2f')}{_fmt(p['cagr'], '9.1%')}"
            f"{_fmt(p['max_drawdown'], '9.1%')}"
        )
    years = sorted(report["references"][0]["per_year"])
    lines += ["", "Sharpe ratio per year", f"{'':<26}" + "".join(f"{y:>7}" for y in years)]
    for name, r in rows:
        cells = (r["per_year"].get(y, {}).get("sharpe") for y in years)
        lines.append(f"{name:<26}" + "".join(_fmt(c, "7.2f") for c in cells))
    lines += ["", "choices (Sharpe ratio of the earlier out-of-sample years)"]
    for family, choices in report["choices"].items():
        for c in choices:
            lines.append(f"  {family:<9}{c['year']}  {c['label']}  {_fmt(c['history_sharpe'])}")
    seconds: dict[str, float] = {}
    for fit in report["fits"]:
        seconds[fit["family"]] = seconds.get(fit["family"], 0.0) + fit["seconds"]
    lines.append("fit time: " + ", ".join(f"{f} {s:.0f} s" for f, s in seconds.items()))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m lab.walkforward", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--start", default=DATA_START)
    parser.add_argument("--end", required=True, help="last day of the out-of-sample span")
    parser.add_argument("--first-year", type=int, default=DEFAULT_FIRST_YEAR)
    parser.add_argument("--min-history", type=int, default=DEFAULT_MIN_HISTORY)
    parser.add_argument("--symbols", nargs="+", default=list(UNIVERSE))
    parser.add_argument(
        "--families", nargs="+", choices=list(DEFAULT_GRID), help="default: all of the grid"
    )
    parser.add_argument("--cache", default=".lab_cache/bars", help="bar cache")
    parser.add_argument(
        "--fit-cache", default=".lab_cache/walkforward/fits", help="fit cache ('' for none)"
    )
    parser.add_argument("--out", default=None, help="report JSON (never overwritten)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    today = dt.date.today().isoformat()
    out = Path(args.out or f".lab_cache/walkforward/walkforward-{today}.json")
    returns_path = out.with_name(f"{out.stem}.returns.parquet")
    if out.exists() or returns_path.exists():
        raise SystemExit(f"{out} exists: results are never overwritten")

    source = CachedBarSource(AlpacaBarSource(), args.cache)
    bars = {}
    for symbol in args.symbols:
        bars[symbol] = frame = source.get_bars(BarRequest(symbol, args.start, args.end))
        print(
            f"{symbol:<6} {len(frame):5d} bars  {frame.index[0].date()} .. {frame.index[-1].date()}"
        )
    families = args.families or list(DEFAULT_GRID)
    report = run_walk_forward(
        bars,
        args.end,
        first_year=args.first_year,
        min_history=args.min_history,
        grid={family: DEFAULT_GRID[family] for family in families},
        cache=args.fit_cache or None,
        progress=(lambda message: print(message, flush=True)) if args.verbose else _quiet,
    )
    returns = report.pop("returns")
    report = {
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "code": code_fingerprint(),
        "start": args.start,
        "universe": list(args.symbols),
        **report,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    returns.to_parquet(returns_path)
    report["returns_file"] = {
        "name": returns_path.name,
        "sha256": hashlib.sha256(returns_path.read_bytes()).hexdigest()[:16],
        "columns": len(returns.columns),
        "rows": len(returns),
    }
    out.write_text(json.dumps(_clean(report), indent=2, allow_nan=False))
    print(_summary(_clean(report)))
    print(f"report: {out}")
    return 0


def _quiet(message: str) -> None:
    pass


if __name__ == "__main__":
    raise SystemExit(main())

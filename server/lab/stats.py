"""Statistical tests of strategies against a benchmark that account for the search.

``python -m lab.stats`` answers, for a tuning report and its daily returns:

* Is a strategy's Sharpe ratio higher than the benchmark's? A stationary bootstrap
  (Politis & Romano 1994) of the difference of the two Sharpe ratios on the same
  resampled days gives a percentile interval and a one-sided p-value; Holm (1979)
  adjusts the p-values over the compared strategies.
* Is the mean excess return over the benchmark above zero? The studentized stationary
  bootstrap of the one strategy's mean at the boundary of the null (the upper p-value
  of the SPA test with one model; the consistent one would centre a clearly poor
  strategy on its own mean and give it about 0.5), Holm over the strategies.
* Is a selected model's Sharpe ratio more than the best of a search would show by
  luck? The deflated Sharpe ratio (Bailey & López de Prado 2014): the probabilistic
  Sharpe ratio (2012) against the expected maximum of as many trials of zero skill,
  with the variance of the trials' Sharpe ratios. N is the number of trials of the
  model's family, of the whole search, and an effective number of independent trials
  (the participation ratio of the eigenvalues of their correlation matrix). As in the
  paper this is measured against zero, which a strategy that is mostly long a rising
  market passes without any skill; the same deflation of the daily excess returns
  over the benchmark (their information ratio, with the spread of the trials'
  information ratios) asks for skill. The selection used the Sharpe ratio, not the
  information ratio, so the deflated information ratio errs on the strict side.
* Does any trial of the search beat the benchmark at all? White's (2000) Reality
  Check and Hansen's (2005) test of superior predictive ability on the mean daily
  excess return, with the lower, consistent and upper p-values. The SPA statistic is
  studentized with the variance of the mean implied by the stationary bootstrap, inside
  every bootstrap replication as well, as arch (K. Sheppard) does; the Reality Check is
  not studentized.
* How long must a track record be? The minimum track record length (Bailey & López de
  Prado 2012) for an information ratio above zero at 95 %.
* Does the excess return rest on a few days? The days with the largest excess returns
  in absolute value and the information ratio without the largest one and three. This
  is a diagnostic, not a test.

The mean block length of the bootstrap is the median of the Politis & White (2004)
estimate, with the correction of Patton, Politis & White (2009), over the excess
returns of the compared strategies.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from statistics import NormalDist
from typing import Any

import numpy as np
import pandas as pd

FORMAT = 1
EULER_GAMMA = 0.5772156649015329
NORMAL = NormalDist()
ALPHA = 0.05
DEFAULT_BENCHMARK = "buy_and_hold"
DEFAULT_REPS = 10_000
DEFAULT_SEED = 20261220
SENSITIVITY = (0.5, 2.0)
INFLUENTIAL = (1, 3)
EPS = np.finfo(float).eps
_CHUNK = 1_000
MIN_COMPARISON_DAYS = 60


class StatsError(ValueError):
    """The input cannot be tested as it is (missing columns, a constant series...)."""


# --- moments, Sharpe ratios ------------------------------------------------------------


def moments(x: Iterable[float]) -> tuple[float, float, float, float]:
    """Mean, standard deviation (ddof 1), skewness and kurtosis (3 for a normal)."""
    values = np.asarray(x, dtype=float)
    mean = float(values.mean())
    centered = values - mean
    m2 = float((centered**2).mean())
    if m2 <= 0:
        raise StatsError("the series is constant")
    skew = float((centered**3).mean() / m2**1.5)
    kurt = float((centered**4).mean() / m2**2)
    return mean, float(values.std(ddof=1)), skew, kurt


def sharpe(x: Iterable[float]) -> float:
    """Sharpe ratio per period (mean over the standard deviation with ddof 1)."""
    values = np.asarray(x, dtype=float)
    std = values.std(ddof=1)
    return float(values.mean() / std) if std > 0 else math.nan


def probabilistic_sharpe_ratio(
    sr: float, sr_star: float, t: int, skew: float, kurt: float
) -> float:
    """P(true Sharpe > sr_star) for an estimate sr from t observations (per period)."""
    variance = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    if variance <= 0:
        raise StatsError("the moments give no variance of the Sharpe ratio")
    return NORMAL.cdf((sr - sr_star) * math.sqrt(t - 1) / math.sqrt(variance))


def expected_max_sharpe(trials_variance: float, n_trials: float) -> float:
    """Expected maximum Sharpe ratio of n trials of zero skill with this variance.

    The approximation of Bailey & López de Prado (2014) is made for many trials; for an
    effective number of trials close to one it falls below zero, and is taken as zero
    (the expectation for a single trial).
    """
    if n_trials <= 1:
        return 0.0
    return max(
        0.0,
        math.sqrt(trials_variance)
        * (
            (1 - EULER_GAMMA) * NORMAL.inv_cdf(1 - 1 / n_trials)
            + EULER_GAMMA * NORMAL.inv_cdf(1 - 1 / (n_trials * math.e))
        ),
    )


def deflated_sharpe_ratio(
    sr: float, t: int, skew: float, kurt: float, trials_variance: float, n_trials: float
) -> tuple[float, float]:
    """The deflated Sharpe ratio and the expected maximum it is measured against."""
    sr0 = expected_max_sharpe(trials_variance, n_trials)
    return probabilistic_sharpe_ratio(sr, sr0, t, skew, kurt), sr0


def min_track_record_length(
    sr: float, sr_star: float, skew: float, kurt: float, alpha: float = ALPHA
) -> float | None:
    """Observations needed for P(true Sharpe > sr_star) >= 1 - alpha (None: never)."""
    if sr <= sr_star:
        return None
    z = NORMAL.inv_cdf(1 - alpha)
    return 1 + (1 - skew * sr + (kurt - 1) / 4 * sr**2) * (z / (sr - sr_star)) ** 2


def effective_trials(x: np.ndarray) -> float:
    """Participation ratio of the correlation eigenvalues: (sum l)^2 / sum l^2.

    1 for identical series, the number of series for uncorrelated ones.
    """
    values = np.asarray(x, dtype=float)
    k = values.shape[1]
    if k == 1:
        return 1.0
    corr = np.corrcoef(values, rowvar=False)
    return float(k**2 / np.sum(corr**2))


def holm(pvalues: Sequence[float]) -> list[float]:
    """Holm's step-down adjustment, in the order of the input."""
    p = np.asarray(pvalues, dtype=float)
    m = len(p)
    order = np.argsort(p, kind="stable")
    adjusted = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[i]))
        adjusted[i] = running
    return adjusted.tolist()


# --- stationary bootstrap --------------------------------------------------------------


def optimal_block_length(x: Iterable[float]) -> float:
    """Mean block length for the stationary bootstrap (Politis & White 2004 with the
    correction of Patton, Politis & White 2009), computed as arch does."""
    values = np.asarray(x, dtype=float)
    nobs = values.shape[0]
    if nobs < 11:
        raise StatsError("at least 11 observations are needed")
    eps = values - values.mean()
    b_max = np.ceil(min(3 * np.sqrt(nobs), nobs / 3))
    kn = max(5, int(np.log10(nobs)))
    m_max = int(np.ceil(np.sqrt(nobs))) + kn
    cv = 2 * np.sqrt(np.log10(nobs) / nobs)
    acv = np.zeros(m_max + 1)
    abs_acorr = np.zeros(m_max + 1)
    opt_m: int | None = None
    for i in range(m_max + 1):
        v1 = eps[i + 1 :] @ eps[i + 1 :]
        v2 = eps[: -(i + 1)] @ eps[: -(i + 1)]
        cross = eps[i:] @ eps[: nobs - i]
        acv[i] = cross / nobs
        abs_acorr[i] = np.abs(cross) / np.sqrt(v1 * v2)
        if i >= kn and opt_m is None and np.all(abs_acorr[i - kn : i] < cv):
            opt_m = i - kn
    m = 2 * max(opt_m, 1) if opt_m is not None else m_max
    m = min(m, m_max)
    g = 0.0
    long_run = acv[0]
    for k in range(1, m + 1):
        lam = 1 if k / m <= 1 / 2 else 2 * (1 - k / m)
        g += 2 * lam * k * acv[k]
        long_run += 2 * lam * acv[k]
    b = ((2 * g**2) / (2 * long_run**2)) ** (1 / 3) * nobs ** (1 / 3)
    return float(min(b, b_max))


def stationary_indices(
    t: int, block: float, reps: int, rng: np.random.Generator, length: int | None = None
) -> np.ndarray:
    """reps x length (default t) resampled positions of a sample of t: blocks of
    geometric length (mean ``block``) starting at random positions and wrapping around
    the end."""
    if block < 1:
        raise StatsError("the mean block length is at least 1")
    length = t if length is None else length
    out = np.empty((reps, length), dtype=np.int32)
    positions = np.arange(length)
    for start in range(0, reps, _CHUNK):
        n = min(_CHUNK, reps - start)
        starts = rng.integers(0, t, size=(n, length))
        new = rng.random((n, length)) < 1.0 / block
        new[:, 0] = True
        last = np.maximum.accumulate(np.where(new, positions, 0), axis=1)
        rows = np.arange(n)[:, None]
        out[start : start + n] = (starts[rows, last] + positions - last) % t
    return out


class BootstrapVariance:
    """t times the variance of the sample mean of each column implied by the stationary
    bootstrap with this mean block length (Politis & Romano 1994): the autocovariance
    weights that give the exact bootstrap variance, as arch's kernel estimator."""

    def __init__(self, t: int, block: float):
        lags = np.arange(t, dtype=float)
        rho = 1.0 - 1.0 / block
        weights = (1.0 - lags / t) * rho**lags + (lags / t) * rho ** (t - lags)
        spectrum = np.fft.rfft(weights).real
        multiplicity = np.full(spectrum.shape[0], 2.0)
        multiplicity[0] = 1.0
        if t % 2 == 0:
            multiplicity[-1] = 1.0
        self.t = t
        self._weights = multiplicity * spectrum / (t * t)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        transform = np.fft.rfft(x - x.mean(axis=0), axis=0)
        periodogram = transform.real**2 + transform.imag**2
        return np.maximum(self._weights @ periodogram, 0.0)


def spa(excess: np.ndarray, indices: np.ndarray, block: float) -> dict[str, Any]:
    """White's Reality Check and Hansen's SPA on the mean of each column of excess
    returns (positive is better than the benchmark), H0: no column has a positive mean.

    ``indices`` are the bootstrap positions (reps x t), shared with the other tests.
    """
    d = np.asarray(excess, dtype=float)
    if d.ndim == 1:
        d = d[:, None]
    t, k = d.shape
    if indices.shape[1] != t:
        raise StatsError("the bootstrap positions do not match the number of days")
    variance = BootstrapVariance(t, block)
    mean = d.mean(axis=0)
    full_variance = variance(d)
    full_scale = np.maximum(np.sqrt(full_variance / t), EPS)
    valid = mean >= -np.sqrt(full_variance / t * 2 * np.log(np.log(t)))
    centers = (np.maximum(mean, 0.0), np.where(valid, mean, 0.0), mean)
    statistic = float(np.max(mean / full_scale))
    rc_statistic = float(np.max(mean))

    reps = indices.shape[0]
    simulated = np.empty((reps, 3))
    simulated_rc = np.empty(reps)
    for b, positions in enumerate(indices):
        sample = d[positions]
        sample_mean = sample.mean(axis=0)
        sample_variance = variance(sample)
        scale = np.maximum(np.sqrt(sample_variance / t), EPS)
        scale = np.where(sample_variance <= EPS * full_variance, full_scale, scale)
        for j, center in enumerate(centers):
            simulated[b, j] = np.max((sample_mean - center) / scale)
        simulated_rc[b] = np.max(sample_mean - mean)

    pvalues = (simulated > statistic).mean(axis=0)
    return {
        "models": k,
        "best": int(np.argmax(mean / full_scale)),
        "statistic": statistic,
        "reality_check": float((simulated_rc > rc_statistic).mean()),
        "spa_lower": float(pvalues[0]),
        "spa_consistent": float(pvalues[1]),
        "spa_upper": float(pvalues[2]),
    }


def _counts(indices: np.ndarray, t: int) -> np.ndarray:
    """How often each day appears in each bootstrap sample (reps x t)."""
    reps = indices.shape[0]
    flat = (np.arange(reps, dtype=np.int64)[:, None] * t + indices).ravel()
    return np.bincount(flat, minlength=reps * t).reshape(reps, t).astype(float)


def bootstrap_sharpe(returns: np.ndarray, counts: np.ndarray) -> np.ndarray:
    """Sharpe ratio per period of each column in every bootstrap sample (reps x k)."""
    t = counts.shape[1]
    m1 = counts @ returns / t
    m2 = counts @ returns**2 / t
    variance = np.maximum(m2 - m1**2, 0.0) * t / (t - 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(variance > 0, m1 / np.sqrt(variance), np.nan)


def compare_sharpe(
    returns: pd.DataFrame,
    benchmark: str,
    reps: int = 2_000,
    seed: int = DEFAULT_SEED,
    periods: int = 252,
    block: float | None = None,
) -> dict[str, Any]:
    """Sharpe ratio of every column against the benchmark on the same resampled days.

    The bootstrap part of ``evaluate`` for strategies that were not searched for (the
    platform's backtest): intervals, the one-sided p-value of the difference and Holm
    over the columns. A column without a Sharpe ratio (it never traded) gets nulls and
    does not count as a test.
    """
    t = len(returns)
    if t < MIN_COMPARISON_DAYS:
        raise StatsError(f"at least {MIN_COMPARISON_DAYS} days are needed, got {t}")
    if returns.isna().any().any():
        raise StatsError("the returns have missing values")
    bench = returns[benchmark].to_numpy(dtype=float)
    names = [c for c in returns.columns if c != benchmark]
    tested = [c for c in names if math.isfinite(sharpe(returns[c]))]
    if block is None:
        excess = [returns[c].to_numpy(dtype=float) - bench for c in tested]
        lengths = [optimal_block_length(f) for f in excess if f.std() > 0]
        block = max(1, round(float(np.median(lengths)))) if lengths else 1
    indices = stationary_indices(t, block, reps, np.random.default_rng(seed))
    series = np.column_stack([returns[c].to_numpy(dtype=float) for c in tested] + [bench])
    boot = bootstrap_sharpe(series, _counts(indices, t))
    observed = [sharpe(series[:, j]) for j in range(series.shape[1])]
    root = math.sqrt(periods)

    strategies: dict[str, Any] = dict.fromkeys(names)
    pvalues = []
    for j, name in enumerate(tested):
        diff = boot[:, j] - boot[:, -1]
        observed_diff = observed[j] - observed[-1]
        defined = ~np.isnan(diff)
        pvalues.append(float(((diff[defined] - observed_diff) >= observed_diff).mean()))
        strategies[name] = {
            "sharpe": observed[j] * root,
            "sharpe_interval": _interval(boot[:, j], root),
            "difference": observed_diff * root,
            "difference_interval": _interval(diff, root),
            "p": pvalues[-1],
        }
    for name, adjusted in zip(tested, holm(pvalues), strict=True):
        strategies[name]["p_holm"] = adjusted
    return _clean(
        {
            "days": t,
            "block_length": block,
            "reps": reps,
            "benchmark": {
                "sharpe": observed[-1] * root,
                "sharpe_interval": _interval(boot[:, -1], root),
            },
            "strategies": strategies,
        }
    )


# --- evaluation of a tuning report -------------------------------------------------------


def _clean(value: Any) -> Any:
    """Strict JSON: NaN and infinities become null, numpy scalars plain numbers."""
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def strict_json(value: Any) -> Any:
    """``value`` with NaN and infinities as null and numpy scalars as plain numbers."""
    return _clean(value)


def _interval(values: np.ndarray, scale: float) -> list[float]:
    low, high = np.nanpercentile(values, [2.5, 97.5])
    return [float(low * scale), float(high * scale)]


def _day(stamp: Any) -> str:
    """The calendar day of an index entry."""
    try:
        return pd.Timestamp(stamp).date().isoformat()
    except (TypeError, ValueError):
        return str(stamp)


def evaluate(
    report: Mapping[str, Any],
    returns: pd.DataFrame,
    benchmark: str = DEFAULT_BENCHMARK,
    reps: int = DEFAULT_REPS,
    seed: int = DEFAULT_SEED,
    block: float | None = None,
    progress: Callable[[str], None] = lambda message: None,
) -> dict[str, Any]:
    """All tests for the rules and the selected models of a tuning or walk-forward report.

    A report with an ``evaluation`` span (walk-forward) is tested on that span only.
    """
    periods = int(report["execution"]["periods_per_year"])
    span = report.get("evaluation")
    if span:
        first, last = pd.Timestamp(span["first"]), pd.Timestamp(span["last"])
        returns = returns.loc[(returns.index >= first) & (returns.index <= last)]
        if len(returns) != span.get("days", len(returns)):
            raise StatsError("the returns do not cover the evaluation span of the report")
    root = math.sqrt(periods)
    references = [ref["name"] for ref in report["references"]]
    families: dict[str, list[str]] = {}
    for trial in report["trials"]:
        families.setdefault(trial["family"], []).append(trial["label"])
    selected = dict(report["selected"])
    labels = [label for members in families.values() for label in members]
    missing = sorted({benchmark, *references, *labels, *selected.values()} - set(returns.columns))
    if missing:
        raise StatsError(f"returns without columns {missing[:5]}")
    if returns.isna().any().any():
        raise StatsError("the returns contain missing values")

    compared = {name: name for name in references if name != benchmark}
    compared.update({family: selected[family] for family in families if family in selected})
    bench = returns[benchmark].to_numpy(dtype=float)
    t = len(bench)
    excess = returns[labels].to_numpy(dtype=float) - bench[:, None]
    column = {label: i for i, label in enumerate(labels)}

    lengths = {
        name: optimal_block_length(returns[col].to_numpy() - bench)
        for name, col in compared.items()
    }
    if block is None:
        block = max(1, round(float(np.median(list(lengths.values())))))
    rng = np.random.default_rng(seed)
    indices = stationary_indices(t, block, reps, rng)
    counts = _counts(indices, t)

    groups = {family: [column[label] for label in members] for family, members in families.items()}
    groups_all = list(range(len(labels)))

    def spreads(values: np.ndarray) -> dict[str, dict[str, float]]:
        """Trials, effective trials and the variance of the trials' Sharpe ratios.

        A trial that never traded counts as a trial but has no Sharpe ratio and adds
        no independent bet.
        """
        ratios = np.array([sharpe(values[:, i]) for i in range(values.shape[1])])
        out = {}
        for name, cols in [*groups.items(), ("all", groups_all)]:
            live = [c for c in cols if math.isfinite(ratios[c])]
            out[name] = {
                "trials": len(cols),
                "effective": effective_trials(values[:, live]) if live else 0.0,
                "variance": float(np.var(ratios[live], ddof=1)) if len(live) > 1 else 0.0,
            }
        return out

    spread_raw = spreads(returns[labels].to_numpy(dtype=float))
    spread_excess = spreads(excess)

    def deflated(
        sr: float, skew: float, kurt: float, spread: Mapping[str, Any], family: str, unit: str
    ) -> dict[str, Any]:
        out = {}
        for scope in (family, "all"):
            info = spread[scope]
            dsr, sr0 = deflated_sharpe_ratio(sr, t, skew, kurt, info["variance"], info["trials"])
            dsr_eff, sr0_eff = deflated_sharpe_ratio(
                sr, t, skew, kurt, info["variance"], info["effective"]
            )
            out["family" if scope == family else "all"] = {
                "trials": info["trials"],
                "effective_trials": info["effective"],
                f"trials_{unit}_std": math.sqrt(info["variance"]) * root,
                f"expected_max_{unit}": sr0 * root,
                "dsr": dsr,
                f"expected_max_{unit}_effective": sr0_eff * root,
                "dsr_effective": dsr_eff,
            }
        return out

    progress(f"block length {block}, {reps} bootstrap samples")
    names = list(compared)
    series = np.column_stack(
        [returns[compared[name]].to_numpy(dtype=float) for name in names] + [bench]
    )
    boot = bootstrap_sharpe(series, counts)
    observed = np.array([sharpe(series[:, j]) for j in range(series.shape[1])])

    strategies: dict[str, dict[str, Any]] = {}
    p_sharpe, p_mean = [], []
    for j, name in enumerate(names):
        diff = boot[:, j] - boot[:, -1]
        observed_diff = observed[j] - observed[-1]
        defined = ~np.isnan(diff)
        p = float(((diff[defined] - observed_diff) >= observed_diff).mean())
        _, _, skew_raw, kurt_raw = moments(series[:, j])
        f = series[:, j] - bench
        mean, std, skew, kurt = moments(f)
        ir = mean / std
        single = spa(f, indices, block)
        trl = min_track_record_length(ir, 0.0, skew, kurt)
        order = np.argsort(-np.abs(f), kind="stable")
        entry: dict[str, Any] = {
            "label": compared[name],
            "kind": "model" if name in families else "rule",
            "block_length_estimate": lengths[name],
            "sharpe": observed[j] * root,
            "sharpe_interval": _interval(boot[:, j], root),
            "psr": probabilistic_sharpe_ratio(observed[j], 0.0, t, skew_raw, kurt_raw),
            "sharpe_difference": observed_diff * root,
            "sharpe_difference_interval": _interval(diff, root),
            "p_sharpe_difference": p,
            "excess": {
                "annual_return": mean * periods,
                "tracking_error": std * root,
                "information_ratio": ir * root,
                "skew": skew,
                "kurtosis": kurt,
                "p_mean": single["spa_upper"],
                "psr": probabilistic_sharpe_ratio(ir, 0.0, t, skew, kurt),
                "min_track_record_days": trl,
                "influence": {
                    "days": [
                        {"day": _day(returns.index[i]), "excess": f[i], "benchmark": bench[i]}
                        for i in order[: max(INFLUENTIAL)]
                    ],
                    "information_ratio_without": {
                        str(k): sharpe(np.delete(f, order[:k])) * root for k in INFLUENTIAL
                    },
                },
            },
        }
        if name in families:
            entry["deflated"] = deflated(
                observed[j], skew_raw, kurt_raw, spread_raw, name, "sharpe"
            )
            entry["excess"]["deflated"] = deflated(ir, skew, kurt, spread_excess, name, "ir")
        strategies[name] = entry
        p_sharpe.append(p)
        p_mean.append(single["spa_upper"])

    for name, adjusted_sharpe, adjusted_mean in zip(
        names, holm(p_sharpe), holm(p_mean), strict=True
    ):
        strategies[name]["p_sharpe_difference_holm"] = adjusted_sharpe
        strategies[name]["excess"]["p_mean_holm"] = adjusted_mean

    def search_tests(positions: np.ndarray, length: float) -> dict[str, Any]:
        tests = {}
        for scope, cols in [("all", groups_all), *groups.items()]:
            result = spa(excess[:, cols], positions, length)
            result["best"] = labels[cols[result["best"]]]
            tests[scope] = result
        return tests

    progress("reality check and SPA over the search")
    search = search_tests(indices, block)
    sensitivity = {}
    for factor in SENSITIVITY:
        length = max(1, round(block * factor))
        if length == block:
            continue
        progress(f"sensitivity: block length {length}")
        positions = stationary_indices(t, length, reps, np.random.default_rng(seed + length))
        sensitivity[str(length)] = {
            scope: {key: value for key, value in result.items() if key != "statistic"}
            for scope, result in search_tests(positions, length).items()
        }

    _, _, skew_bench, kurt_bench = moments(bench)
    return _clean(
        {
            "format": FORMAT,
            "selection": report.get("selection", {}).get("kind", "validation"),
            "benchmark": {
                "name": benchmark,
                "sharpe": observed[-1] * root,
                "sharpe_interval": _interval(boot[:, -1], root),
                "psr": probabilistic_sharpe_ratio(observed[-1], 0.0, t, skew_bench, kurt_bench),
            },
            "observations": t,
            "first_day": str(returns.index[0]),
            "last_day": str(returns.index[-1]),
            "periods_per_year": periods,
            "bootstrap": {
                "method": "stationary",
                "block_length": block,
                "block_length_rule": "median Politis & White (2004) of the compared excess returns",
                "reps": reps,
                "seed": seed,
            },
            "strategies": strategies,
            "search": search,
            "sensitivity": sensitivity,
        }
    )


# --- command line ------------------------------------------------------------------------


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _fmt(value: float | None, digits: int = 2) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:+.1f}%"


def _ci(pair: Sequence[float | None]) -> str:
    return f"[{_fmt(pair[0])}, {_fmt(pair[1])}]"


def summary(result: Mapping[str, Any]) -> str:
    """The results as plain text tables."""
    periods = result["periods_per_year"]
    bench = result["benchmark"]
    boot = result["bootstrap"]
    strategies = result["strategies"]
    lines = [
        f"{result['observations']} days {result['first_day'][:10]} .. {result['last_day'][:10]}, "
        f"stationary bootstrap: block {boot['block_length']}, {boot['reps']} samples",
        f"benchmark {bench['name']}: Sharpe {_fmt(bench['sharpe'])} "
        f"{_ci(bench['sharpe_interval'])}, PSR {_fmt(bench['psr'])}",
    ]
    if result.get("selection") == "walk-forward":
        lines.append(
            "models selected walk-forward (out of sample): their deflated Sharpe ratio is a"
            " conservative bound"
        )
    lines += [
        "",
        "Sharpe ratio against the benchmark (p one-sided, Holm over the strategies)",
        f"{'strategy':<14}{'Sharpe':>8}{'95% CI':>16}{'PSR':>6}"
        f"{'dSharpe':>9}{'95% CI':>16}{'p':>7}{'Holm':>7}",
    ]
    for name, s in strategies.items():
        lines.append(
            f"{name:<14}{_fmt(s['sharpe']):>8}{_ci(s['sharpe_interval']):>16}{_fmt(s['psr']):>6}"
            f"{_fmt(s['sharpe_difference']):>9}{_ci(s['sharpe_difference_interval']):>16}"
            f"{_fmt(s['p_sharpe_difference'], 3):>7}{_fmt(s['p_sharpe_difference_holm'], 3):>7}"
        )
    lines += [
        "",
        "Excess return over the benchmark (p: bootstrap of the mean, Holm; IR without the"
        " 1 and 3 days of the largest excess)",
        f"{'strategy':<14}{'return':>8}{'IR':>7}{'p':>7}{'Holm':>7}{'PSR':>6}{'MinTRL':>8}"
        f"{'IR-1':>7}{'IR-3':>7}  largest",
    ]
    for name, s in strategies.items():
        e = s["excess"]
        trl = e["min_track_record_days"]
        without = e["influence"]["information_ratio_without"]
        top = e["influence"]["days"][0]
        lines.append(
            f"{name:<14}{_pct(e['annual_return']):>8}{_fmt(e['information_ratio']):>7}"
            f"{_fmt(e['p_mean'], 3):>7}{_fmt(e['p_mean_holm'], 3):>7}{_fmt(e['psr']):>6}"
            f"{'—' if trl is None else f'{trl / periods:.1f}y':>8}"
            f"{_fmt(without['1']):>7}{_fmt(without['3']):>7}  {top['day']} {_pct(top['excess'])}"
        )
    lines += [
        "",
        "Deflated Sharpe ratio of the selected models: Sharpe ratio against zero and"
        " information ratio against the benchmark",
        f"{'model':<10}{'trials':<8}{'N':>5}{'Neff':>6}{'SR0':>6}{'DSR':>6}{'DSReff':>8}"
        f"{'Neff':>6}{'IR0':>6}{'DSR':>6}{'DSReff':>8}",
    ]
    for name, s in strategies.items():
        if "deflated" not in s:
            continue
        for scope in ("family", "all"):
            r, x = s["deflated"][scope], s["excess"]["deflated"][scope]
            lines.append(
                f"{name:<10}{scope:<8}{r['trials']:>5}{_fmt(r['effective_trials'], 1):>6}"
                f"{_fmt(r['expected_max_sharpe']):>6}{_fmt(r['dsr']):>6}{_fmt(r['dsr_effective']):>8}"
                f"{_fmt(x['effective_trials'], 1):>6}{_fmt(x['expected_max_ir']):>6}"
                f"{_fmt(x['dsr']):>6}{_fmt(x['dsr_effective']):>8}"
            )
    lines += [
        "",
        "Does any trial beat the benchmark? Reality Check and SPA (lower, consistent, upper)",
        f"{'search':<10}{'models':>7}{'RC':>7}{'SPA l':>7}{'SPA c':>7}{'SPA u':>7}  best",
    ]
    for scope, r in result["search"].items():
        lines.append(
            f"{scope:<10}{r['models']:>7}{_fmt(r['reality_check'], 3):>7}"
            f"{_fmt(r['spa_lower'], 3):>7}{_fmt(r['spa_consistent'], 3):>7}"
            f"{_fmt(r['spa_upper'], 3):>7}  {r['best']}"
        )
    for length, tests in result["sensitivity"].items():
        cells = ", ".join(
            f"{scope} RC {_fmt(r['reality_check'], 3)} SPA {_fmt(r['spa_consistent'], 3)}"
            for scope, r in tests.items()
        )
        lines.append(f"block {length}: {cells}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m lab.stats", description=__doc__.split("\n")[0])
    parser.add_argument("--report", required=True, help="tuning report (JSON)")
    parser.add_argument("--returns", help="daily returns of the report (default: next to it)")
    parser.add_argument("--benchmark", default=DEFAULT_BENCHMARK)
    parser.add_argument("--reps", type=int, default=DEFAULT_REPS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--block", type=float, help="mean block length (default: estimated)")
    parser.add_argument(
        "--out", help="output JSON (default: <report>.stats.json, never overwritten)"
    )
    args = parser.parse_args(argv)

    report_path = Path(args.report)
    report = json.loads(report_path.read_text())
    returns_path = (
        Path(args.returns)
        if args.returns
        else report_path.with_name(report["returns_file"]["name"])
    )
    returns_sha = _sha256(returns_path)
    if not returns_sha.startswith(report["returns_file"]["sha256"]):
        raise SystemExit(f"{returns_path} is not the returns file the report was written with")
    out = Path(args.out) if args.out else report_path.with_name(report_path.stem + ".stats.json")
    if out.exists():
        raise SystemExit(f"{out} exists; results are never overwritten")

    result = evaluate(
        report,
        pd.read_parquet(returns_path),
        benchmark=args.benchmark,
        reps=args.reps,
        seed=args.seed,
        block=args.block,
        progress=lambda message: print(message, flush=True),
    )
    result = {
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "code": _sha256(Path(__file__))[:16],
        "source": {
            "report": report_path.name,
            "report_sha256": _sha256(report_path),
            "returns": returns_path.name,
            "returns_sha256": returns_sha,
        },
        **result,
    }
    out.write_text(json.dumps(result, indent=2, allow_nan=False))
    print(summary(result))
    print(f"\nwritten {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

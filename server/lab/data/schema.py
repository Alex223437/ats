"""Canonical bar format shared by every part of the framework.

Every data source returns bars in this shape, so the backtest engine, metrics and
models never need to know where the data came from.

Contract:
    * index named ``timestamp``: tz-aware UTC ``DatetimeIndex``, strictly increasing;
    * columns ``open``, ``high``, ``low``, ``close``, ``volume`` (float64, no NaN);
    * optional columns ``vwap`` and ``trade_count``.
"""

from __future__ import annotations

import hashlib

import pandas as pd

PRICE_COLUMNS: tuple[str, ...] = ("open", "high", "low", "close")
REQUIRED_COLUMNS: tuple[str, ...] = (*PRICE_COLUMNS, "volume")
OPTIONAL_COLUMNS: tuple[str, ...] = ("vwap", "trade_count")
INDEX_NAME = "timestamp"


class BarValidationError(ValueError):
    """Raised when a frame does not follow the canonical bar contract."""


def empty_bars() -> pd.DataFrame:
    """Return an empty frame that satisfies the bar contract."""
    index = pd.DatetimeIndex([], tz="UTC", name=INDEX_NAME).as_unit("ns")
    return pd.DataFrame({col: pd.Series(dtype="float64") for col in REQUIRED_COLUMNS}, index=index)


def validate_bars(df: pd.DataFrame) -> pd.DataFrame:
    """Check that ``df`` follows the bar contract.

    Returns the same frame so the call can be chained. All detected problems are
    reported together in one ``BarValidationError``.
    """
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise BarValidationError(f"missing columns: {missing}")

    index = df.index
    if not isinstance(index, pd.DatetimeIndex):
        raise BarValidationError("index must be a DatetimeIndex")

    problems: list[str] = []
    if index.tz is None or str(index.tz) != "UTC":
        problems.append(f"index must be tz-aware UTC, got tz={index.tz}")
    if index.name != INDEX_NAME:
        problems.append(f"index must be named '{INDEX_NAME}', got '{index.name}'")
    if index.has_duplicates:
        first = index[index.duplicated()][0]
        problems.append(f"duplicate timestamps (first: {first})")
    if not index.is_monotonic_increasing:
        problems.append("index is not sorted in ascending order")

    if len(df):
        problems.extend(_value_problems(df))

    if problems:
        raise BarValidationError("; ".join(problems))
    return df


def _value_problems(df: pd.DataFrame) -> list[str]:
    nan_columns = [col for col in REQUIRED_COLUMNS if df[col].isna().any()]
    if nan_columns:
        # Comparisons with NaN are meaningless, report this alone.
        return [f"NaN values in columns {nan_columns}"]

    o, h, low, c, v = (df[col] for col in REQUIRED_COLUMNS)
    checks = {
        "non-positive prices": (df[list(PRICE_COLUMNS)] <= 0).any(axis=1),
        "high below open/close/low": (h < o) | (h < c) | (h < low),
        "low above open/close": (low > o) | (low > c),
        "negative volume": v < 0,
    }
    problems = []
    for label, mask in checks.items():
        if mask.any():
            problems.append(f"{label}: {int(mask.sum())} rows (first: {df.index[mask][0]})")
    return problems


def frame_fingerprint(df: pd.DataFrame) -> str:
    """Return a SHA-256 digest of the frame's index, columns and values.

    Used to record exactly which data an experiment ran on. The digest is stable
    for a given pandas version.
    """
    digest = hashlib.sha256()
    digest.update("|".join(map(str, df.columns)).encode())
    digest.update(pd.util.hash_pandas_object(df, index=True).to_numpy().tobytes())
    return digest.hexdigest()

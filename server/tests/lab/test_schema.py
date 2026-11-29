from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from lab.data import BarValidationError, empty_bars, frame_fingerprint, validate_bars


def test_valid_bars_pass_and_are_returned_unchanged(make_bars):
    df = make_bars()
    assert validate_bars(df) is df


def test_empty_bars_satisfy_contract():
    validate_bars(empty_bars())


def test_missing_column_is_reported(make_bars):
    with pytest.raises(BarValidationError, match="missing columns"):
        validate_bars(make_bars().drop(columns="volume"))


def test_naive_index_is_rejected(make_bars):
    df = make_bars()
    df.index = df.index.tz_localize(None)
    with pytest.raises(BarValidationError, match="UTC"):
        validate_bars(df)


def test_non_utc_index_is_rejected(make_bars):
    df = make_bars()
    df.index = df.index.tz_convert("America/New_York")
    with pytest.raises(BarValidationError, match="UTC"):
        validate_bars(df)


def test_duplicate_and_unsorted_index_are_reported_together(make_bars):
    df = make_bars()
    df = pd.concat([df.iloc[[2]], df])
    with pytest.raises(BarValidationError) as info:
        validate_bars(df)
    assert "duplicate" in str(info.value)
    assert "not sorted" in str(info.value)


@pytest.mark.parametrize(
    ("column", "factor", "message"),
    [
        ("high", 0.5, "high below"),
        ("low", 2.0, "low above"),
        ("close", -1.0, "non-positive"),
        ("volume", -1.0, "negative volume"),
    ],
)
def test_inconsistent_values_are_reported(make_bars, column, factor, message):
    df = make_bars()
    df.loc[df.index[1], column] *= factor
    with pytest.raises(BarValidationError, match=message):
        validate_bars(df)


def test_nan_values_are_reported(make_bars):
    df = make_bars()
    df.loc[df.index[0], "close"] = np.nan
    with pytest.raises(BarValidationError, match="NaN"):
        validate_bars(df)


def test_fingerprint_is_deterministic_and_sensitive_to_values(make_bars):
    df = make_bars()
    assert frame_fingerprint(df) == frame_fingerprint(df.copy())

    changed = df.copy()
    changed.loc[changed.index[3], "close"] += 0.01
    assert frame_fingerprint(changed) != frame_fingerprint(df)

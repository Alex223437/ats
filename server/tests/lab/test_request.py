from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest

from lab.data import BarRequest


def test_date_only_bounds_cover_whole_days():
    request = BarRequest(" aapl ", "2024-01-01", "2024-12-31")
    assert request.symbol == "AAPL"
    assert request.start == pd.Timestamp("2024-01-01 00:00:00", tz="UTC")
    assert request.end == pd.Timestamp("2024-12-31 23:59:59", tz="UTC")


def test_date_objects_behave_like_date_strings():
    by_object = BarRequest("AAPL", dt.date(2024, 1, 1), dt.date(2024, 12, 31))
    by_string = BarRequest("AAPL", "2024-01-01", "2024-12-31")
    assert (by_object.start, by_object.end) == (by_string.start, by_string.end)


def test_aware_datetimes_are_converted_to_utc():
    end = pd.Timestamp("2024-06-03 16:00", tz="America/New_York")
    request = BarRequest("AAPL", "2024-06-03", end, timeframe="1Hour")
    assert request.end == pd.Timestamp("2024-06-03 20:00", tz="UTC")


def test_defaults_follow_methodology():
    request = BarRequest("AAPL", "2024-01-01", "2024-02-01")
    assert (request.timeframe, request.adjustment, request.feed) == ("1Day", "all", "sip")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"timeframe": "15Min"},
        {"adjustment": "none"},
        {"feed": "otc"},
    ],
)
def test_unsupported_options_are_rejected(kwargs):
    with pytest.raises(ValueError, match="unsupported"):
        BarRequest("AAPL", "2024-01-01", "2024-02-01", **kwargs)


def test_start_after_end_is_rejected():
    with pytest.raises(ValueError, match="after"):
        BarRequest("AAPL", "2024-02-01", "2024-01-01")


def test_cache_key_is_stable_and_distinguishes_options():
    a = BarRequest("AAPL", "2024-01-01", "2024-12-31")
    b = BarRequest("aapl", dt.date(2024, 1, 1), "2024-12-31")
    c = BarRequest("AAPL", "2024-01-01", "2024-12-31", adjustment="raw")
    assert a.cache_key() == b.cache_key()
    assert a.cache_key() != c.cache_key()
    assert "/" not in a.cache_key() and ":" not in a.cache_key()

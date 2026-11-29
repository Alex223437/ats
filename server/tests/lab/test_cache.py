from __future__ import annotations

import pandas as pd
import pytest

from lab.data import BarRequest, CachedBarSource, empty_bars


class CountingSource:
    def __init__(self, df: pd.DataFrame | None = None, error: Exception | None = None) -> None:
        self.df = df
        self.error = error
        self.calls = 0

    def get_bars(self, request: BarRequest) -> pd.DataFrame:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.df


REQUEST = BarRequest("AAPL", "2024-01-01", "2024-01-31")


def test_second_request_is_served_from_disk(tmp_path, make_bars):
    source = CountingSource(make_bars())
    cached = CachedBarSource(source, tmp_path)

    first = cached.get_bars(REQUEST)
    second = cached.get_bars(REQUEST)

    assert source.calls == 1
    assert cached.path_for(REQUEST).exists()
    pd.testing.assert_frame_equal(first, second)


def test_cached_file_survives_a_new_cache_instance(tmp_path, make_bars):
    df = make_bars()
    CachedBarSource(CountingSource(df), tmp_path).get_bars(REQUEST)

    offline = CountingSource(error=AssertionError("network must not be used"))
    restored = CachedBarSource(offline, tmp_path).get_bars(REQUEST)

    pd.testing.assert_frame_equal(restored, df)
    assert offline.calls == 0


def test_different_requests_use_different_files(tmp_path, make_bars):
    source = CountingSource(make_bars())
    cached = CachedBarSource(source, tmp_path)
    cached.get_bars(REQUEST)
    cached.get_bars(BarRequest("AAPL", "2024-01-01", "2024-01-31", adjustment="raw"))

    assert source.calls == 2
    assert len(list(tmp_path.glob("*.parquet"))) == 2


def test_empty_result_round_trips(tmp_path):
    cached = CachedBarSource(CountingSource(empty_bars()), tmp_path)
    cached.get_bars(REQUEST)
    restored = CachedBarSource(CountingSource(error=AssertionError()), tmp_path).get_bars(REQUEST)
    assert restored.empty


def test_failed_download_leaves_no_file(tmp_path):
    cached = CachedBarSource(CountingSource(error=RuntimeError("boom")), tmp_path)
    with pytest.raises(RuntimeError):
        cached.get_bars(REQUEST)
    assert list(tmp_path.iterdir()) == []

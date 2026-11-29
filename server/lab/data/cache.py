"""Local Parquet cache in front of any bar source.

Experiments re-run many times on the same history; the cache makes them fast,
independent of the network and reproducible (the same file is read every time).
"""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from .request import BarRequest, BarSource
from .schema import INDEX_NAME, validate_bars


class CachedBarSource:
    """Wraps a ``BarSource``; each distinct ``BarRequest`` is stored in one file."""

    def __init__(self, source: BarSource, cache_dir: str | os.PathLike[str]) -> None:
        self._source = source
        self._cache_dir = Path(cache_dir)

    def path_for(self, request: BarRequest) -> Path:
        return self._cache_dir / f"{request.cache_key()}.parquet"

    def get_bars(self, request: BarRequest) -> pd.DataFrame:
        path = self.path_for(request)
        if path.exists():
            return validate_bars(_read(path))

        df = validate_bars(self._source.get_bars(request))
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_name(path.name + ".tmp")
        df.to_parquet(tmp_path)
        os.replace(tmp_path, path)  # atomic: a crash never leaves a half-written file
        return df


def _read(path: Path) -> pd.DataFrame:
    df = pd.read_parquet(path)
    index = pd.DatetimeIndex(df.index)
    index = index.tz_localize("UTC") if index.tz is None else index.tz_convert("UTC")
    df.index = index.as_unit("ns").rename(INDEX_NAME)
    return df

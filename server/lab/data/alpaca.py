"""Historical bars from the Alpaca Market Data API (v2).

Fixes two problems of the original platform's ``data/alpaca_data.py``:
    * all result pages are downloaded (the old code read only the first 10 000 bars
      and silently dropped the rest of a long history);
    * prices are adjusted for splits and dividends by default (the old code used
      ``adjustment=raw``, so a split looked like a price crash).

Note: Alpaca's free plan serves historical SIP data except for the most recent
15 minutes, which never matters for daily bars ending in the past.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterable, Mapping
from typing import Any

import pandas as pd
import requests

from .request import BarRequest
from .schema import INDEX_NAME, OPTIONAL_COLUMNS, REQUIRED_COLUMNS, empty_bars, validate_bars

DEFAULT_BASE_URL = "https://data.alpaca.markets/v2/stocks"
MAX_PAGE_LIMIT = 10_000
# The free market data plan refuses SIP data of the last 15 minutes (HTTP 403 "subscription
# does not permit querying recent SIP data"), also when a request only ends in the future:
# such a request is cut a little earlier. A daily bar is final long before that.
SIP_DELAY = pd.Timedelta(minutes=16)
RETRY_STATUSES: frozenset[int] = frozenset({429, 500, 502, 503, 504})

# Alpaca bar fields -> canonical column names.
_FIELD_MAP = {
    "t": INDEX_NAME,
    "o": "open",
    "h": "high",
    "l": "low",
    "c": "close",
    "v": "volume",
    "vw": "vwap",
    "n": "trade_count",
}


class AlpacaError(RuntimeError):
    """Alpaca could not be queried (credentials, HTTP error, broken pagination)."""


class AlpacaBarSource:
    """Loads bars for one symbol at a time, following pagination to the end.

    Credentials default to the ``ALPACA_API_KEY`` and ``ALPACA_API_SECRET``
    environment variables used by the rest of the platform. ``session`` and
    ``sleep`` can be replaced in tests.
    """

    def __init__(
        self,
        api_key: str | None = None,
        api_secret: str | None = None,
        *,
        session: Any = None,
        base_url: str = DEFAULT_BASE_URL,
        page_limit: int = MAX_PAGE_LIMIT,
        max_retries: int = 3,
        backoff_seconds: float = 1.0,
        timeout_seconds: float = 30.0,
        max_pages: int = 10_000,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], pd.Timestamp] = lambda: pd.Timestamp.now(tz="UTC"),
    ) -> None:
        api_key = api_key or os.getenv("ALPACA_API_KEY")
        api_secret = api_secret or os.getenv("ALPACA_API_SECRET")
        if not api_key or not api_secret:
            raise AlpacaError("missing credentials: set ALPACA_API_KEY and ALPACA_API_SECRET")
        if not 1 <= page_limit <= MAX_PAGE_LIMIT:
            raise ValueError(f"page_limit must be between 1 and {MAX_PAGE_LIMIT}")
        if max_retries < 0:
            raise ValueError("max_retries must not be negative")

        self._headers = {"APCA-API-KEY-ID": api_key, "APCA-API-SECRET-KEY": api_secret}
        self._session = session if session is not None else requests.Session()
        self._base_url = base_url.rstrip("/")
        self._page_limit = page_limit
        self._max_retries = max_retries
        self._backoff_seconds = backoff_seconds
        self._timeout_seconds = timeout_seconds
        self._max_pages = max_pages
        self._sleep = sleep
        self._clock = clock

    def get_bars(self, request: BarRequest) -> pd.DataFrame:
        url = f"{self._base_url}/{request.symbol}/bars"
        end = request.end
        if request.feed == "sip":
            end = min(end, self._clock() - SIP_DELAY)
        if end < request.start:
            return validate_bars(empty_bars())
        params: dict[str, Any] = {
            "timeframe": request.timeframe,
            "start": _rfc3339(request.start),
            "end": _rfc3339(end),
            "adjustment": request.adjustment,
            "feed": request.feed,
            "limit": self._page_limit,
            "sort": "asc",
        }

        rows: list[Mapping[str, Any]] = []
        page_token: str | None = None
        for _ in range(self._max_pages):
            page_params = {**params, "page_token": page_token} if page_token else params
            payload = self._get_json(url, page_params)
            rows.extend(payload.get("bars") or [])
            page_token = payload.get("next_page_token")
            if not page_token:
                return validate_bars(bars_to_frame(rows))
        raise AlpacaError(
            f"pagination for {request.symbol} did not end after {self._max_pages} pages"
        )

    def _get_json(self, url: str, params: Mapping[str, Any]) -> dict[str, Any]:
        retry_reason = ""
        for attempt in range(self._max_retries + 1):
            try:
                response = self._session.get(
                    url, params=dict(params), headers=self._headers, timeout=self._timeout_seconds
                )
            except (requests.ConnectionError, requests.Timeout) as exc:
                retry_reason = f"network error: {exc}"
            else:
                if response.status_code == 200:
                    return response.json()
                if response.status_code not in RETRY_STATUSES:
                    detail = response.text[:300]
                    raise AlpacaError(
                        f"Alpaca returned HTTP {response.status_code} for {url}: {detail}"
                    )
                retry_reason = f"HTTP {response.status_code}"

            if attempt < self._max_retries:
                self._sleep(self._backoff_seconds * 2**attempt)
        raise AlpacaError(
            f"Alpaca request failed after {self._max_retries + 1} attempts ({retry_reason})"
        )


def bars_to_frame(rows: Iterable[Mapping[str, Any]]) -> pd.DataFrame:
    """Convert raw Alpaca bar objects to the canonical frame (not yet validated)."""
    rows = list(rows)
    if not rows:
        return empty_bars()

    df = pd.DataFrame.from_records(rows).rename(columns=_FIELD_MAP)
    df[INDEX_NAME] = pd.to_datetime(df[INDEX_NAME], utc=True)
    df = df.set_index(INDEX_NAME).sort_index()
    df.index = df.index.as_unit("ns")

    columns = [col for col in (*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS) if col in df.columns]
    return df[columns].astype("float64")


def _rfc3339(ts: pd.Timestamp) -> str:
    return ts.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")

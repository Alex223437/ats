from __future__ import annotations

from typing import Any

import pandas as pd
import pytest
import requests

from lab.data import AlpacaBarSource, AlpacaError, BarRequest, BarValidationError


class FakeResponse:
    def __init__(self, status_code: int, payload: Any = None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self) -> Any:
        return self._payload


class FakeSession:
    """Returns prepared responses (or raises prepared exceptions) in order."""

    def __init__(self, *responses: FakeResponse | Exception) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def get(self, url: str, params: dict, headers: dict, timeout: float) -> FakeResponse:
        self.calls.append({"url": url, "params": params, "headers": headers, "timeout": timeout})
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def bar(day: int, close: float = 100.0) -> dict[str, Any]:
    return {
        "t": f"2024-01-{day:02d}T05:00:00Z",
        "o": close,
        "h": close + 1,
        "l": close - 1,
        "c": close,
        "v": 1000,
        "n": 10,
        "vw": close,
    }


REQUEST = BarRequest("AAPL", "2024-01-01", "2024-01-31")


def make_source(session: FakeSession, sleeps: list[float] | None = None) -> AlpacaBarSource:
    sleep_log = sleeps if sleeps is not None else []
    return AlpacaBarSource("key", "secret", session=session, sleep=sleep_log.append)


def test_all_pages_are_downloaded_and_merged():
    session = FakeSession(
        FakeResponse(200, {"bars": [bar(2), bar(3)], "next_page_token": "abc"}),
        FakeResponse(200, {"bars": [bar(4)], "next_page_token": None}),
    )
    df = make_source(session).get_bars(REQUEST)

    assert len(df) == 3
    assert list(df.columns) == ["open", "high", "low", "close", "volume", "vwap", "trade_count"]
    assert df.index[0] == pd.Timestamp("2024-01-02 05:00", tz="UTC")
    assert df.index.is_monotonic_increasing
    assert "page_token" not in session.calls[0]["params"]
    assert session.calls[1]["params"]["page_token"] == "abc"


def test_request_parameters_and_credentials_are_sent():
    session = FakeSession(FakeResponse(200, {"bars": [bar(2)], "next_page_token": None}))
    make_source(session).get_bars(REQUEST)

    call = session.calls[0]
    assert call["url"].endswith("/v2/stocks/AAPL/bars")
    assert call["params"] == {
        "timeframe": "1Day",
        "start": "2024-01-01T00:00:00Z",
        "end": "2024-01-31T23:59:59Z",
        "adjustment": "all",
        "feed": "sip",
        "limit": 10_000,
        "sort": "asc",
    }
    assert call["headers"] == {"APCA-API-KEY-ID": "key", "APCA-API-SECRET-KEY": "secret"}


def test_no_bars_give_an_empty_valid_frame():
    session = FakeSession(FakeResponse(200, {"bars": None, "next_page_token": None}))
    df = make_source(session).get_bars(REQUEST)
    assert df.empty
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]


def test_rate_limit_and_network_errors_are_retried_with_backoff():
    session = FakeSession(
        FakeResponse(429, text="slow down"),
        requests.ConnectionError("reset"),
        FakeResponse(200, {"bars": [bar(2)], "next_page_token": None}),
    )
    sleeps: list[float] = []
    df = make_source(session, sleeps).get_bars(REQUEST)

    assert len(df) == 1
    assert sleeps == [1.0, 2.0]


def test_client_errors_fail_immediately():
    session = FakeSession(FakeResponse(403, text="forbidden"))
    sleeps: list[float] = []
    with pytest.raises(AlpacaError, match="HTTP 403"):
        make_source(session, sleeps).get_bars(REQUEST)
    assert sleeps == []


def test_retries_are_limited():
    session = FakeSession(*[FakeResponse(503) for _ in range(4)])
    with pytest.raises(AlpacaError, match="after 4 attempts"):
        make_source(session).get_bars(REQUEST)


def test_endless_pagination_is_stopped():
    session = FakeSession(
        *[FakeResponse(200, {"bars": [], "next_page_token": "x"}) for _ in range(3)]
    )
    source = AlpacaBarSource("key", "secret", session=session, max_pages=3, sleep=lambda _: None)
    with pytest.raises(AlpacaError, match="did not end"):
        source.get_bars(REQUEST)


def test_invalid_data_from_api_is_rejected():
    broken = bar(2) | {"h": 50.0}  # high below close
    session = FakeSession(FakeResponse(200, {"bars": [broken], "next_page_token": None}))
    with pytest.raises(BarValidationError, match="high below"):
        make_source(session).get_bars(REQUEST)


def test_missing_credentials_are_reported(monkeypatch):
    monkeypatch.delenv("ALPACA_API_KEY", raising=False)
    monkeypatch.delenv("ALPACA_API_SECRET", raising=False)
    with pytest.raises(AlpacaError, match="missing credentials"):
        AlpacaBarSource(session=FakeSession())


def test_a_request_ending_after_now_is_cut_before_the_free_plans_sip_delay():
    # The forward run asks for the bars "up to the end of today" 95 minutes after the
    # close; the free plan refuses SIP data of the last 15 minutes.
    now = pd.Timestamp("2026-12-21T22:35:00Z")
    session = FakeSession(FakeResponse(200, {"bars": [bar(2)], "next_page_token": None}))
    source = AlpacaBarSource("key", "secret", session=session, clock=lambda: now)
    source.get_bars(BarRequest("AAPL", "2026-12-01", "2026-12-21"))
    assert session.calls[0]["params"]["end"] == "2026-12-21T22:19:00Z"

    # IEX has no such delay; a past end stays as it is.
    session = FakeSession(*[FakeResponse(200, {"bars": [], "next_page_token": None})] * 2)
    source = AlpacaBarSource("key", "secret", session=session, clock=lambda: now)
    source.get_bars(BarRequest("AAPL", "2026-12-01", "2026-12-21", feed="iex"))
    source.get_bars(BarRequest("AAPL", "2026-12-01", "2026-12-18"))
    assert [c["params"]["end"] for c in session.calls] == [
        "2026-12-21T23:59:59Z",
        "2026-12-18T23:59:59Z",
    ]


def test_a_request_entirely_within_the_sip_delay_asks_nothing():
    now = pd.Timestamp("2026-12-21T22:35:00Z")
    session = FakeSession()
    source = AlpacaBarSource("key", "secret", session=session, clock=lambda: now)
    bars = source.get_bars(BarRequest("AAPL", "2026-12-21T22:30:00Z", "2026-12-21"))
    assert bars.empty and session.calls == []

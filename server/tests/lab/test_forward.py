"""Forward test (lab.forward): daily records of the frozen strategies' signals, the hash
chain, catch-up of missed days, and refusals (missing bars, a changed journal)."""

from __future__ import annotations

import datetime as dt
import json

import pandas as pd
import pytest

from lab import forward, models, registry, tune, tuning
from lab.data import BarRequest

FREEZE = "2021-12-31"
SMALL_GRID = {"logreg": {"C": (0.1,)}}


def _business_market(momentum_market, n=2_100, seed=0):
    bars = momentum_market(n, seed=seed)
    index = pd.bdate_range("2014-03-03 05:00", periods=n, tz="UTC", name="timestamp")
    bars.index = index.as_unit("ns")
    return bars


@pytest.fixture(scope="module")
def market(momentum_market):
    return {f"S{i}": _business_market(momentum_market, seed=i) for i in range(3)}


@pytest.fixture(scope="module")
def frozen_root(market, tmp_path_factory):
    report = tuning.run_tuning(
        market, "2019-12-31", "2021-06-30", grid=SMALL_GRID, horizons=(1,), entries=(0.5,)
    )
    report.pop("returns")
    report = tune._clean({**report, "start": "2014-03-03", "universe": sorted(market)})
    root = tmp_path_factory.mktemp("frozen") / "2021-12-31"
    registry.freeze_selection(report, market, FREEZE, root, "report.json", "abc")
    return root


class FakeSource:
    def __init__(self, market, missing=None):
        self.market, self.missing = market, missing or set()

    def get_bars(self, request: BarRequest) -> pd.DataFrame:
        bars = self.market[request.symbol]
        bars = bars.loc[(bars.index >= request.start) & (bars.index <= request.end)]
        return bars.loc[[d.date() not in self.missing for d in bars.index]]


class FakeCalendar:
    """Business days, open 14:30 and close 21:00 UTC (winter hours)."""

    def sessions(self, start, end):
        days = pd.bdate_range(start, end)
        return [
            forward.Session(
                d.date(),
                pd.Timestamp(f"{d.date()} 14:30", tz="UTC"),
                pd.Timestamp(f"{d.date()} 21:00", tz="UTC"),
            )
            for d in days
        ]


def at(text):
    return pd.Timestamp(text, tz="UTC")


def run(frozen_root, journal, market, now, **kwargs):
    return forward.run(
        frozen_root, journal, FakeSource(market), FakeCalendar(), now=at(now), **kwargs
    )


def test_a_record_waits_until_the_evening_volume_is_in(frozen_root, market, tmp_path):
    # 2022-01-03 is the first trading day after the freeze (Friday 2021-12-31). The close
    # is final at 21:45 UTC, the volume of the evening session four hours after the close.
    for early in ("2022-01-03 21:30", "2022-01-03 22:35", "2022-01-04 01:15"):
        assert run(frozen_root, tmp_path, market, early) == []
    assert forward.record_paths(tmp_path) == []
    assert len(run(frozen_root, tmp_path, market, "2022-01-04 01:35")) == 1


def test_records_hold_the_frozen_signals_and_form_a_chain(frozen_root, market, tmp_path):
    written = run(frozen_root, tmp_path, market, "2022-01-06 01:35")
    assert [p.stem for p in written] == ["2022-01-03", "2022-01-04", "2022-01-05"]
    assert forward.verify(tmp_path, frozen_root) == 3

    frozen = registry.load_registry(frozen_root)
    names = [rule.name for rule in models.rules()] + ["logreg"]
    first = json.loads(written[0].read_text())
    assert first["prev_sha256"] == registry.sha256_file(frozen_root / registry.REGISTRY)
    assert first["for_open_of"] == "2022-01-04" and sorted(first["positions"]) == sorted(names)
    assert list(first["probabilities"]) == ["logreg"]
    for path in written:
        record = json.loads(path.read_text())
        day = pd.Timestamp(record["day"], tz="UTC") + pd.Timedelta(days=1)
        for name, item in frozen.items():
            for symbol, bars in market.items():
                window = bars.loc[bars.index < day].iloc[-forward.HISTORY_BARS :]
                expected = item.strategy.signal(window).iloc[-1]
                assert record["positions"][name][symbol] == expected
        assert all(b["rows"] == forward.HISTORY_BARS for b in record["bars"].values())
    # Written at once on the last evening: the first two were too late for their open.
    assert [json.loads(p.read_text())["catch_up"] for p in written] == [True, True, False]

    assert run(frozen_root, tmp_path, market, "2022-01-06 05:35") == []  # nothing new


def test_a_missed_day_is_caught_up_with_its_own_bars_only(frozen_root, market, tmp_path):
    run(frozen_root, tmp_path, market, "2022-01-04 01:35")
    later = run(frozen_root, tmp_path, market, "2022-01-08 01:35", until=dt.date(2022, 1, 6))
    assert [p.stem for p in later] == ["2022-01-04", "2022-01-05", "2022-01-06"]
    last_bar = json.loads(later[0].read_text())["bars"]["S0"]["last"]
    assert last_bar.startswith("2022-01-04")
    assert forward.verify(tmp_path, frozen_root) == 4


def test_a_day_without_its_bar_is_refused(frozen_root, market, tmp_path):
    source = FakeSource(market, missing={dt.date(2022, 1, 4)})
    with pytest.raises(forward.ForwardError, match="no bar for 2022-01-04"):
        forward.run(frozen_root, tmp_path, source, FakeCalendar(), now=at("2022-01-05 01:35"))
    assert [p.stem for p in forward.record_paths(tmp_path)] == ["2022-01-03"]


def test_the_records_agree_with_a_backtest_over_the_whole_history(frozen_root, market, tmp_path):
    for day in range(4, 9):  # one record every evening, the last of Friday the 7th
        run(frozen_root, tmp_path, market, f"2022-01-{day:02d} 01:35")
    found = forward.compare(frozen_root, tmp_path, FakeSource(market))
    assert sorted(found) == sorted([rule.name for rule in models.rules()] + ["logreg"])
    for name, item in found.items():
        assert (item["positions"], item["changed"]) == (5 * len(market), []), name
        assert max(item["probability_changes"], default=0) < 1e-9, name


def test_a_bar_completed_after_the_record_shows_up(frozen_root, market, tmp_path):
    class Early(FakeSource):
        """The volume of the evening session is still missing in the last bar."""

        def get_bars(self, request):
            bars = super().get_bars(request).copy()
            bars.iloc[-1, bars.columns.get_loc("volume")] *= 0.5
            return bars

    forward.run(frozen_root, tmp_path, Early(market), FakeCalendar(), now=at("2022-01-04 01:35"))
    found = forward.compare(frozen_root, tmp_path, FakeSource(market))
    assert max(found["logreg"]["probability_changes"]) > 1e-4
    assert found["buy_and_hold"]["changed"] == found["sma_50_200"]["changed"] == []


def test_records_are_never_rewritten_and_changes_break_the_chain(frozen_root, market, tmp_path):
    written = run(frozen_root, tmp_path, market, "2022-01-06 01:35")
    with pytest.raises(FileExistsError):
        forward.write_record(tmp_path, json.loads(written[1].read_text()))

    record = json.loads(written[1].read_text())
    record["positions"]["logreg"]["S0"] = 1.0 - record["positions"]["logreg"]["S0"]
    written[1].write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")
    with pytest.raises(forward.ForwardError, match="hash chain"):
        forward.verify(tmp_path, frozen_root)
    with pytest.raises(forward.ForwardError, match="hash chain"):  # run checks first
        run(frozen_root, tmp_path, market, "2022-01-07 01:35")


def test_a_removed_record_breaks_the_chain(frozen_root, market, tmp_path):
    written = run(frozen_root, tmp_path, market, "2022-01-06 01:35")
    written[1].unlink()
    with pytest.raises(forward.ForwardError, match="hash chain"):
        forward.verify(tmp_path, frozen_root)


def test_alpaca_calendar_sessions_are_in_utc_with_early_closes():
    winter = forward.parse_session({"date": "2026-12-24", "open": "09:30", "close": "13:00"})
    assert winter.open == at("2026-12-24 14:30") and winter.close == at("2026-12-24 18:00")
    summer = forward.parse_session({"date": "2027-07-01", "open": "09:30", "close": "16:00"})
    assert summer.close == at("2027-07-01 20:00")

    class Response:
        status_code = 200

        @staticmethod
        def json():
            return [{"date": "2026-12-21", "open": "09:30", "close": "16:00"}]

    class Session:
        def get(self, url, params, headers, timeout):
            assert url == "https://paper.example/v2/calendar"
            assert params == {"start": "2026-12-19", "end": "2026-12-21"}
            assert headers["APCA-API-KEY-ID"] == "k"
            return Response()

    calendar = forward.AlpacaCalendar("https://paper.example/", "k", "s", session=Session())
    (session,) = calendar.sessions(dt.date(2026, 12, 19), dt.date(2026, 12, 21))
    assert session.close == at("2026-12-21 21:00")

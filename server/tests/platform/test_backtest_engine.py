"""services.backtest_engine: signals to positions, execution through lab.engine, the same
days and costs for every strategy, and the comparison with buy-and-hold."""

from __future__ import annotations

import datetime as dt
import json
import types

import numpy as np
import pandas as pd
import pytest

from lab import metrics, stats
from lab.data import validate_bars
from lab.engine import CostModel, ExecutionConfig, run_backtest
from services import backtest_engine as engine
from services import rule_engine

START, END, TODAY = dt.date(2024, 1, 2), dt.date(2025, 6, 30), dt.date(2025, 12, 1)


def _prices(index, seed):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, len(index))))
    open_ = np.r_[100.0, close[:-1]] * np.exp(rng.normal(0, 0.002, len(index)))
    high = np.maximum(open_, close) * 1.004
    low = np.minimum(open_, close) * 0.996
    frame = pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": 1e6}, index=index
    )
    return validate_bars(frame)


class Source:
    """Synthetic daily and hourly bars; remembers what was asked for."""

    def __init__(self):
        days = pd.bdate_range("2022-06-01", "2025-11-28", tz=engine.MARKET_TZ)
        daily = pd.DatetimeIndex(days.tz_convert("UTC"), name="timestamp").as_unit("ns")
        hours = [d + pd.Timedelta(hours=h) for d in days for h in range(10, 16)]
        hourly = pd.DatetimeIndex(hours).tz_convert("UTC").as_unit("ns").rename("timestamp")
        self.data = {"1Day": _prices(daily, 1), "1Hour": _prices(hourly, 2)}
        self.requests = []

    def get_bars(self, request):
        self.requests.append(request)
        bars = self.data[request.timeframe]
        return bars[(bars.index >= request.start) & (bars.index <= request.end)]


def _strategy(id=1, buy=None, sell=None, **fields):
    defaults = {
        "id": id,
        "title": f"S{id}",
        "strategy_type": "custom",
        "buy_signals": buy or [{"indicator": "SMA", "operator": ">", "value": 0}],
        "sell_signals": sell or [{"indicator": "SMA", "operator": "<", "value": 0}],
        "signal_logic": "AND",
        "confirmation_candles": 1,
        "stop_loss": None,
        "take_profit": None,
        "sl_tp_is_percent": True,
        "default_timeframe": "1D",
        "training_from_date": None,
        "training_to_date": None,
        "allow_short": False,
    }
    return types.SimpleNamespace(**{**defaults, **fields})


def _compare(strategies, source=None, **options):
    options = {"start": START, "end": END, "today": TODAY, **options}
    return engine.compare(strategies, "SPY", source=source or Source(), **options)


def _mask(text):
    return pd.Series([c == "1" for c in text])


def test_a_sell_closes_and_opens_a_short_only_when_allowed():
    buy, sell = _mask("1000001100"), _mask("0011110000")
    long_only = engine.target_positions(buy, sell, allow_short=False)
    assert list(long_only) == [1, 1, 0, 0, 0, 0, 1, 1, 1, 1]
    both = engine.target_positions(buy, sell, allow_short=True)
    assert list(both) == [1, 1, 0, -1, -1, -1, 0, 1, 1, 1]
    # Both sides at once: the buy wins, as in the automation.
    assert list(engine.target_positions(_mask("011"), _mask("111"), True)) == [-1, 0, 1]


def test_a_signal_counts_after_its_confirmation_candles():
    signal = _mask("1101110")
    assert list(engine.confirmed(signal, 3)) == list(_mask("0000010"))
    assert list(engine.confirmed(signal, None)) == list(signal)


def test_rules_trade_through_lab_engine_with_a_warm_up_before_the_start():
    source = Source()
    result = _compare([_strategy()], source)
    row = result["strategies"][0]

    bars = source.data["1Day"]
    signals = rule_engine.apply_strategy(bars.rename(columns=str.capitalize), _strategy())
    target = engine.target_positions(signals["Buy_Signal"], signals["Sell_Signal"], False)
    window = bars[(bars.index.date >= START) & (bars.index.date <= END)]
    config = ExecutionConfig(costs=CostModel(slippage_bps=5, borrow_bps_per_year=100))
    direct = run_backtest(window, target.loc[window.index], config)
    # The SMA of 50 bars is known from the first day of the test on.
    assert row["metrics"]["total_return"] == pytest.approx(direct.total_return)
    assert row["metrics"]["sharpe"] == pytest.approx(metrics.sharpe_ratio(direct.returns))
    assert len(row["trades"]) == len(direct.trades) == row["metrics"]["trades"]
    assert row["trades"][0]["entry_price"] == pytest.approx(direct.trades["entry_price"].iloc[0])

    request = source.requests[0]
    assert (request.adjustment, request.feed) == ("all", "sip")
    assert result["first_day"] == "2024-01-02" and result["last_day"] == "2025-06-30"
    json.dumps(result, allow_nan=False)


def test_buy_and_hold_is_the_benchmark_of_every_strategy():
    result = _compare([_strategy(1), _strategy(2, default_timeframe="1H")])
    hold = result["benchmark"]["metrics"]
    assert hold["trades"] == 1 and hold["exposure"] > 0.99
    last = result["curve"][-1]
    assert last[engine.BENCHMARK] == pytest.approx(hold["total_return"], abs=1e-6)
    for row in result["strategies"]:
        # The hourly strategy is measured on the same trading days as the daily one.
        assert last[str(row["id"])] == pytest.approx(row["metrics"]["total_return"], abs=1e-6)
        assert row["comparison"]["p_holm"] >= row["comparison"]["p"]
    assert result["strategies"][1]["timeframe"] == "1H"
    assert result["test"]["days"] == result["days"]


def test_a_failing_strategy_does_not_stop_the_others():
    result = _compare([_strategy(1), _strategy(2, default_timeframe="1Min")])
    good, bad = result["strategies"]
    assert "metrics" in good and "at most 92 days" in bad["error"]
    assert "metrics" not in bad and "2" not in result["curve"][0]


def test_a_strategy_that_sells_short_is_tested_as_it_trades():
    careful, bold = _compare([_strategy(1), _strategy(2, allow_short=True)])["strategies"]
    assert {t["side"] for t in careful["trades"]} == {"long"}
    assert {t["side"] for t in bold["trades"]} == {"long", "short"}
    assert bold["notes"] == ["It also sells short, as its settings allow."]
    everybody = _compare([_strategy(1)], allow_short=True)["strategies"][0]
    assert everybody["metrics"]["total_return"] == bold["metrics"]["total_return"]


def test_exits_and_notes():
    percent = _compare([_strategy(stop_loss=2.0, take_profit=3.0)])["strategies"][0]
    assert {t["exit_reason"] for t in percent["trades"]} >= {"stop_loss", "take_profit"}
    dollars = _compare([_strategy(stop_loss=2.0, sl_tp_is_percent=False)])["strategies"][0]
    assert "dollars" in dollars["notes"][0]
    assert {t["exit_reason"] for t in dollars["trades"]} <= {"signal", "end_of_data"}
    legacy = _compare([_strategy(buy=[{"indicator": "EMA_10", "operator": ">", "value": 0}])])
    row = legacy["strategies"][0]
    assert "no longer supported" in row["notes"][0]
    assert row["metrics"]["trades"] == 0 and row["comparison"] is None


def test_the_network_warns_about_its_training_period_and_missing_model():
    seen = []

    def predictor(strategy_id, bars):
        seen.append((strategy_id, bars))
        signal = np.where(np.arange(len(bars)) % 40 < 20, "BUY", "Sell")
        return pd.DataFrame({"signal": signal, "confidence": 0.9}, index=bars.index)

    network = _strategy(
        3,
        strategy_type="ml_tf",
        training_ticker="SPY",
        training_from_date=dt.date(2024, 5, 1),
        training_to_date=dt.date(2024, 9, 1),
    )
    source = Source()
    row = _compare([network], source, predictor=predictor)["strategies"][0]
    assert row["metrics"]["trades"] > 5 and "too good to trust" in row["notes"][0]
    assert seen[0][0] == 3 and "Close" in seen[0][1]
    assert "split" in {r.adjustment for r in source.requests}
    later = _compare([network], start=dt.date(2024, 10, 1), predictor=predictor)
    assert later["strategies"][0]["notes"] == []

    assert "not trained yet" in _compare([network])["strategies"][0]["error"]
    network.training_ticker = "AAPL"
    assert "knows only AAPL" in _compare([network])["strategies"][0]["error"]


def test_the_running_day_is_left_out_and_bad_requests_are_refused():
    source = Source()
    result = _compare([_strategy()], source, end=TODAY, today=dt.date(2025, 6, 17))
    assert result["last_day"] == "2025-06-16"
    with pytest.raises(engine.BacktestError, match="before it ends"):
        _compare([_strategy()], start=END, end=START)
    with pytest.raises(engine.BacktestError, match="at most 4"):
        _compare([_strategy(i) for i in range(5)])


def test_a_short_period_has_results_but_no_test():
    result = _compare([_strategy()], start=dt.date(2025, 5, 20))
    assert result["test"] is None and "comparison" not in result["strategies"][0]
    assert result["strategies"][0]["metrics"]["total_return"] is not None


def test_daily_returns_of_intraday_equity():
    index = pd.DatetimeIndex(
        ["2024-01-02T15:00Z", "2024-01-02T20:00Z", "2024-01-04T15:00Z"], tz="UTC"
    )
    equity = pd.Series([100.0, 110.0, 121.0], index=index)
    days = pd.Index([dt.date(2024, 1, d) for d in (2, 3, 4)])
    assert list(engine.daily_returns(equity, days, 100.0)) == pytest.approx([0.1, 0.0, 0.1])


def test_compare_sharpe_gives_the_numbers_of_the_full_evaluation():
    rng = np.random.default_rng(5)
    index = pd.bdate_range("2024-01-02", periods=300, tz="UTC")
    market = rng.normal(0.0005, 0.01, 300)
    returns = pd.DataFrame(
        {
            "buy_and_hold": market,
            "sma": market * (rng.random(300) > 0.4),
            "m[0]": market + rng.normal(0.0003, 0.004, 300),
            "m[1]": market + rng.normal(0, 0.004, 300),
        },
        index=index,
    )
    report = {
        "execution": {"periods_per_year": 252},
        "references": [{"name": "buy_and_hold"}, {"name": "sma"}],
        "trials": [{"label": "m[0]", "family": "m"}, {"label": "m[1]", "family": "m"}],
        "selected": {"m": "m[0]"},
    }
    full = stats.evaluate(report, returns, reps=400, seed=9, block=5)["strategies"]
    short = stats.compare_sharpe(
        returns[["buy_and_hold", "sma", "m[0]"]], "buy_and_hold", reps=400, seed=9, block=5
    )["strategies"]
    for ours, theirs in (("sma", "sma"), ("m[0]", "m")):
        assert short[ours]["p"] == full[theirs]["p_sharpe_difference"]
        assert short[ours]["p_holm"] == full[theirs]["p_sharpe_difference_holm"]
        assert short[ours]["difference_interval"] == full[theirs]["sharpe_difference_interval"]
    idle = returns.assign(idle=0.0)[["buy_and_hold", "idle"]]
    assert stats.compare_sharpe(idle, "buy_and_hold", reps=50)["strategies"] == {"idle": None}

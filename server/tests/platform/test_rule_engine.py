"""services.rule_engine: indicator definitions, AND/OR, warm-up, and the same signals for
the backtest and the live path."""

from __future__ import annotations

import types

import numpy as np
import pandas as pd
import pytest

from lab.features import rsi as wilder_rsi
from services import rule_engine
from utils.simulate_rule_strategy import simulate_rule_strategy


def _bars(n=400, seed=0):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.015, n)))
    index = pd.date_range("2024-01-02", periods=n, freq="D", tz="UTC", name="Date")
    return pd.DataFrame({"Close": close, "Volume": 1_000}, index=index)


def _strategy(buy, sell, logic="AND"):
    return types.SimpleNamespace(
        buy_signals=buy, sell_signals=sell, signal_logic=logic, stop_loss=None, take_profit=None
    )


def test_indicators_are_scale_free_and_defined_after_their_warm_up():
    bars = _bars()
    v = rule_engine.indicator_values(bars["Close"], rule_engine.INDICATORS)
    close = bars["Close"]

    pd.testing.assert_series_equal(v["RSI"], 100 * wilder_rsi(close, 14), check_names=False)
    sma10, sma50 = close.rolling(10).mean(), close.rolling(50).mean()
    pd.testing.assert_series_equal(v["SMA"], 100 * (sma10 / sma50 - 1), check_names=False)
    assert v["SMA"].iloc[:49].isna().all() and v["SMA"].iloc[49:].notna().all()
    assert v["MACD"].iloc[:34].isna().all() and v["MACD"].iloc[34:].notna().all()
    assert v["Bollinger Bands"].iloc[:19].isna().all()

    # The same strategy means the same on a ticker ten times as expensive.
    scaled = rule_engine.indicator_values(10 * close, rule_engine.INDICATORS)
    pd.testing.assert_frame_equal(v, scaled.assign(SMA_Short=v.SMA_Short, SMA_Long=v.SMA_Long))


def test_bollinger_percent_b_is_zero_at_the_lower_and_one_at_the_upper_band():
    close = pd.Series(np.r_[np.tile([99.0, 101.0], 10), 101.0], dtype=float)
    pct_b = rule_engine.indicator_values(close, ["Bollinger Bands"])["Bollinger Bands"]
    window = close.iloc[-20:]
    mean, sd = window.mean(), window.std(ddof=0)
    assert pct_b.iloc[-1] == pytest.approx((101 - (mean - 2 * sd)) / (4 * sd))
    flat = rule_engine.indicator_values(pd.Series([5.0] * 30), ["Bollinger Bands"])
    assert flat["Bollinger Bands"].isna().all()  # no band, no signal


def test_indicators_match_the_ta_library():
    ta = pytest.importorskip("ta")
    close = _bars(600)["Close"]
    v = rule_engine.indicator_values(close, rule_engine.INDICATORS)
    bands = ta.volatility.BollingerBands(close, window=20, window_dev=2)
    pd.testing.assert_series_equal(
        v["Bollinger Bands"].iloc[19:], bands.bollinger_pband().iloc[19:], check_names=False
    )
    # ta starts the signal line and Wilder's averages a few bars later or earlier; the
    # start of a recursion fades out.
    histogram = ta.trend.MACD(close, 26, 12, 9).macd_diff()
    np.testing.assert_allclose(
        v["MACD"].iloc[200:], (100 * histogram / close).iloc[200:], rtol=1e-6
    )
    reference = ta.momentum.RSIIndicator(close, 14).rsi()
    np.testing.assert_allclose(v["RSI"].iloc[300:], reference.iloc[300:], rtol=1e-6)


def test_signal_logic_joins_the_rules_of_a_side():
    bars = _bars()
    low = {"indicator": "RSI", "operator": "<", "value": 45}
    up = {"indicator": "SMA", "operator": ">", "value": 0}
    v = rule_engine.indicator_values(bars["Close"], ["RSI", "SMA"])
    a, b = v["RSI"] < 45, v["SMA"] > 0
    both = rule_engine.apply_rules(bars, [low, up], [], "AND")
    either = rule_engine.apply_rules(bars, [low, up], [], "OR")
    assert (both["Buy_Signal"] == (a & b)).all() and (either["Buy_Signal"] == (a | b)).all()
    assert either["Buy_Signal"].sum() > both["Buy_Signal"].sum() > 0
    # No sell rule: never sells. Unset logic: all rules, as the editor shows it.
    assert not both["Sell_Signal"].any()
    unset = rule_engine.apply_rules(bars, [low, up], [], None)
    pd.testing.assert_series_equal(unset["Buy_Signal"], both["Buy_Signal"])
    with pytest.raises(ValueError, match="AND or OR"):
        rule_engine.apply_rules(bars, [low], [], "XOR")


def test_rules_do_not_hold_on_undefined_values_and_reject_unknown_names():
    bars = _bars(80)
    rule = {"indicator": "SMA", "operator": "<", "value": 1e9}
    result = rule_engine.apply_rules(bars, [rule], [], "OR")
    assert not result["Buy_Signal"].iloc[:49].any() and result["Buy_Signal"].iloc[49:].all()
    assert rule_engine.ready(result, [rule]) and not rule_engine.ready(result.iloc[:40], [rule])
    with pytest.raises(ValueError, match="unknown indicator"):
        rule_engine.indicator_values(bars["Close"], ["EMA_10"])
    with pytest.raises(ValueError, match="unknown operator"):
        rule_engine.apply_rules(
            bars, [{"indicator": "RSI", "operator": "!=", "value": 1}], [], "AND"
        )


def test_a_saved_rule_on_an_unknown_indicator_never_holds():
    # Strategies saved before the rule engine may use names it does not know.
    bars = _bars()
    legacy = {"indicator": "EMA_10", "operator": ">", "value": 0}
    rsi = {"indicator": "RSI", "operator": "<", "value": 45}
    both = rule_engine.apply_rules(bars, [legacy, rsi], [legacy], "AND")
    either = rule_engine.apply_rules(bars, [legacy, rsi], [], "OR")
    assert not both["Buy_Signal"].any() and not both["Sell_Signal"].any()
    expected = rule_engine.apply_rules(bars, [rsi], [], "OR")["Buy_Signal"]
    pd.testing.assert_series_equal(either["Buy_Signal"], expected)
    assert either.attrs["unknown_rules"] == [legacy]
    assert rule_engine.ready(either, [legacy, rsi])


def test_new_strategies_are_validated_against_the_indicators():
    pytest.importorskip("email_validator")  # the schemas package needs the platform deps
    from pydantic import ValidationError

    from schemas.strategy import CustomStrategyCreate

    fields = {
        "title": "x",
        "sell_signals": [],
        "market_check_frequency": "1 Hour",
        "automation_mode": "NotifyOnly",
        "signal_logic": "AND",
        "confirmation_candles": 1,
        "order_type": "market",
        "use_notional": True,
        "trade_amount": 100,
        "use_balance_percent": False,
        "stop_loss": None,
        "take_profit": None,
        "sl_tp_is_percent": True,
        "default_timeframe": "1D",
    }
    ok = CustomStrategyCreate(buy_signals=[{"indicator": "SMA", "value": 0}], **fields)
    assert ok.buy_signals[0].indicator == "SMA"
    with pytest.raises(ValidationError, match="Unknown indicator EMA_10"):
        CustomStrategyCreate(buy_signals=[{"indicator": "EMA_10", "value": 0}], **fields)


def test_value_of_the_sma_rule_counts():
    bars = _bars()
    crossing = rule_engine.apply_rules(bars, [{"indicator": "SMA", "value": 0}], [], "AND")
    wide = rule_engine.apply_rules(bars, [{"indicator": "SMA", "value": 3}], [], "AND")
    assert crossing["Buy_Signal"].sum() > wide["Buy_Signal"].sum()


def test_the_backtest_trades_the_signals_of_the_live_path():
    bars = _bars()
    strategy = _strategy(
        [{"indicator": "RSI", "operator": "<", "value": 40}],
        [{"indicator": "RSI", "operator": ">", "value": 60}],
    )
    live = rule_engine.apply_strategy(bars, strategy)
    trades, equity, _, _ = simulate_rule_strategy(strategy, bars)
    first = live.index[live["Buy_Signal"] | live["Sell_Signal"]][0]
    assert trades[0]["time"] == first
    assert trades[0]["action"] == ("buy" if live.loc[first, "Buy_Signal"] else "sell")
    opened = [t for t in trades if t["result"] == "opened"]
    assert all(
        live.loc[t["time"], "Buy_Signal" if t["action"] == "buy" else "Sell_Signal"] for t in opened
    )
    assert len(equity) == len(bars)


def test_the_backtest_uses_bars_before_its_start_as_warm_up():
    bars = _bars()
    strategy = _strategy([{"indicator": "SMA", "operator": ">", "value": -100}], [])
    start = bars.index[100].tz_convert(None).to_pydatetime()  # naive, as the API sends it
    trades, equity, _, _ = simulate_rule_strategy(strategy, bars, start=start)
    # The 50-bar average is defined before the start, so the first bar of the test buys.
    assert trades[0]["time"] == bars.index[100] and len(equity) == len(bars) - 100


def test_apply_saved_strategy_uses_the_rule_engine():
    pytest.importorskip("psycopg2")
    from services.strategy_service import StrategyService

    bars = _bars()
    strategy = _strategy(
        [{"indicator": "MACD", "operator": ">", "value": 0}],
        [{"indicator": "Bollinger Bands", "operator": ">", "value": 1}],
        "OR",
    )

    class Query:
        def filter(self, *args):
            return self

        def first(self):
            return strategy

    db = types.SimpleNamespace(query=lambda model: Query())
    result = StrategyService.apply_saved_strategy(bars, 7, db)
    pd.testing.assert_frame_equal(result, rule_engine.apply_strategy(bars, strategy))


def test_history_covers_the_warm_up_of_every_timeframe():
    bars_a_day = {"1Min": 390, "5Min": 78, "1H": 7, "1D": 1}
    for timeframe, per_day in bars_a_day.items():
        trading_days = rule_engine.history(timeframe).days * 5 / 7 - 2  # weekends, a holiday
        assert trading_days * per_day >= 3 * rule_engine.WARMUP_BARS
    assert rule_engine.history("weird") == rule_engine.history("1D")


def test_fetch_history_follows_every_page(monkeypatch):
    from data import alpaca_data

    pages = [
        {"bars": {"SPY": [_bar("2024-01-02T14:30:00Z", 1.0)]}, "next_page_token": "x"},
        {"bars": {"SPY": [_bar("2024-01-02T14:31:00Z", 2.0)]}, "next_page_token": None},
    ]
    seen = []

    def get(url, headers, params):
        seen.append(params.get("page_token"))
        return types.SimpleNamespace(
            raise_for_status=lambda: None, json=lambda: pages[len(seen) - 1]
        )

    monkeypatch.setattr(alpaca_data.requests, "get", get)
    df = alpaca_data.fetch_history_alpaca(
        "SPY",
        pd.Timestamp("2024-01-02").to_pydatetime(),
        pd.Timestamp("2024-01-03").to_pydatetime(),
        "1Min",
    )
    assert seen == [None, "x"] and list(df["Close"]) == [1.0, 2.0]


def _bar(t, close):
    return {"t": t, "o": close, "h": close, "l": close, "c": close, "v": 10}

import pandas as pd

from services.rule_engine import apply_strategy


def simulate_rule_strategy(
    strategy, df: pd.DataFrame, start=None
) -> tuple[list[dict], list[dict], str | None, float | None]:
    """Backtest of a rule strategy on the signals of ``services.rule_engine``.

    The signals are those the automation computes on the same bars. The indicators use
    every bar of ``df``; trading starts at ``start`` (default: the first bar), so bars
    before it serve only as the indicators' warm-up.
    """
    df = df.rename(columns={"close": "Close", "volume": "Volume"})
    signals = apply_strategy(df, strategy)
    df = df.assign(Buy=signals["Buy_Signal"], Sell=signals["Sell_Signal"])
    if start is not None:
        start = pd.Timestamp(start)
        if df.index.tz is not None:
            start = start.tz_localize("UTC") if start.tz is None else start.tz_convert("UTC")
        df = df[df.index >= start]

    position = None
    entry_price = None
    trades_log = []
    equity_curve = []

    cumulative_pnl = 0.0

    for index, row in df.iterrows():
        current_price = row["Close"]
        realized_pnl = 0.0

        if position in ("long", "short"):
            sl_triggered = tp_triggered = False

            if strategy.stop_loss:
                sl_threshold = entry_price * (1 - strategy.stop_loss / 100) if position == "long" else entry_price * (1 + strategy.stop_loss / 100)
                sl_triggered = current_price <= sl_threshold if position == "long" else current_price >= sl_threshold

            if strategy.take_profit:
                tp_threshold = entry_price * (1 + strategy.take_profit / 100) if position == "long" else entry_price * (1 - strategy.take_profit / 100)
                tp_triggered = current_price >= tp_threshold if position == "long" else current_price <= tp_threshold

            if sl_triggered or tp_triggered:
                exit_price = current_price
                trade_pnl = (
                    ((exit_price - entry_price) / entry_price) * 100
                    if position == "long"
                    else ((entry_price - exit_price) / entry_price) * 100
                )
                realized_pnl = trade_pnl
                trades_log.append({
                    "action": "exit",
                    "price": round(exit_price, 2),
                    "result": "stop_loss" if sl_triggered else "take_profit",
                    "pnl": round(trade_pnl, 4),
                    "time": index
                })
                position = None
                entry_price = None

        if row["Buy"] and position is None:
            position = "long"
            entry_price = current_price
            trades_log.append({"action": "buy", "price": round(entry_price, 2), "result": "opened", "pnl": 0, "time": index})

        elif row["Sell"] and position is None:
            position = "short"
            entry_price = current_price
            trades_log.append({"action": "sell", "price": round(entry_price, 2), "result": "opened", "pnl": 0, "time": index})

        elif row["Sell"] and position == "long":
            exit_price = current_price
            trade_pnl = ((exit_price - entry_price) / entry_price) * 100
            realized_pnl = trade_pnl
            trades_log.append({"action": "sell", "price": round(exit_price, 2), "result": "closed", "pnl": round(trade_pnl, 4), "time": index})
            position = None
            entry_price = None

        elif row["Buy"] and position == "short":
            exit_price = current_price
            trade_pnl = ((entry_price - exit_price) / entry_price) * 100
            realized_pnl = trade_pnl
            trades_log.append({"action": "buy", "price": round(exit_price, 2), "result": "closed", "pnl": round(trade_pnl, 4), "time": index})
            position = None
            entry_price = None

        cumulative_pnl += realized_pnl

        unrealized_pnl = 0.0
        if position == "long":
            unrealized_pnl = ((current_price - entry_price) / entry_price) * 100
        elif position == "short":
            unrealized_pnl = ((entry_price - current_price) / entry_price) * 100

        equity_curve.append({
            "date": index.isoformat(),
            "pnl": round(cumulative_pnl + unrealized_pnl, 4)
        })

    return trades_log, equity_curve, position, entry_price
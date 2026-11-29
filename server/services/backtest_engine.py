from datetime import datetime, timedelta
from models import Strategy
from schemas import BacktestRequest
from sqlalchemy.orm import Session
from data.alpaca_data import fetch_history_alpaca, fetch_long_history
from ai_model.predictors.predict_signals_batch import predict_signals_batch
from utils.simulate_rule_strategy import simulate_rule_strategy
from utils.simulate_ai_strategy import simulate_ai_strategy
from utils.calculate_metrics import calculate_metrics, calculate_equity_curve
import pandas as pd

def run_backtest(strategy_id: int, request: BacktestRequest, user_id: int, db: Session):
    strategy = db.query(Strategy).filter_by(id=strategy_id, user_id=user_id).first()
    if not strategy:
        raise ValueError("Strategy not found")
    
    date_diff = (request.end_date - request.start_date).days
    if date_diff > 31:
        df = fetch_long_history(
            symbol=request.ticker,
            start=request.start_date,
            end=request.end_date,
            timeframe="1Hour"
        )
    else:
        df = fetch_history_alpaca(
            symbol=request.ticker,
            start=request.start_date,
            end=request.end_date,
            timeframe="1Hour"
        )

    if df is None or df.empty:
        raise ValueError("Historical data is empty or not available for the specified ticker and date range")

    if strategy.strategy_type == "ml_tf":
        trades_log, equity_curve, position, entry_price = simulate_ai_strategy(
            ticker=request.ticker,
            user_id=user_id,
            df=df
        )
    else:
        trades_log, equity_curve, position, entry_price = simulate_rule_strategy(strategy, df)

    metrics = calculate_metrics(trades_log, equity_curve)

   # 📦 Сохраняем всё в один CSV
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    filename = f"backtest_full_{request.ticker}_{timestamp}.csv"

    with open(filename, "w", encoding="utf-8") as f:
        f.write("# METRICS\n")
        for k, v in metrics.items():
            f.write(f"{k},{v}\n")

        f.write("\n# TRADES_LOG\n")
        pd.DataFrame(trades_log).to_csv(f, index=False)

        f.write("\n# EQUITY_CURVE\n")
        pd.DataFrame(equity_curve).to_csv(f, index=False)

        f.write("\n# RAW_DATA\n")
        df.to_csv(f)

    


    return {
        "metrics": metrics,
        "equity_curve": equity_curve,
        "trades": [
            {
                "action": t["action"],
                "price": t["price"],
                "result": t["result"],
                "pnl": t["pnl"],
                "time": t["time"].isoformat() if isinstance(t["time"], pd.Timestamp) else t["time"]
            } for t in trades_log
        ]
    }

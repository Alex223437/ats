from datetime import datetime, timedelta

import pandas as pd

from data.alpaca_data import fetch_history_alpaca


def fetch_intraday_alpaca(
    symbol: str, timeframe: str = "5Min", start_date: datetime = None, end_date: datetime = None
) -> pd.DataFrame:
    """
    Recent bars from Alpaca (IEX feed, raw prices), every page of them: a cut-off page
    would drop the newest bars, the ones the signal is computed on.
    """
    end = end_date or datetime.utcnow()
    start = start_date or (end - timedelta(days=7))
    return fetch_history_alpaca(symbol=symbol, start=start, end=end, timeframe=timeframe)

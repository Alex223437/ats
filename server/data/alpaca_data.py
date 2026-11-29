import requests
import pandas as pd
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta

load_dotenv()

ALPACA_API_KEY = os.getenv("ALPACA_API_KEY")
ALPACA_SECRET_KEY = os.getenv("ALPACA_API_SECRET")
ALPACA_BASE_URL = "https://data.alpaca.markets/v2/stocks/bars"


def fetch_history_alpaca(
    symbol: str,
    start: datetime,
    end: datetime,
    timeframe: str = "1Hour"
) -> pd.DataFrame:
    headers = {
        "APCA-API-KEY-ID": ALPACA_API_KEY,
        "APCA-API-SECRET-KEY": ALPACA_SECRET_KEY,
    }

    params = {
        "symbols": symbol,
        "timeframe": timeframe,
        "start": start.replace(tzinfo=None).isoformat() + "Z",
        "end": end.replace(tzinfo=None).isoformat() + "Z",
        "limit": 10000,
        "feed": "iex",
        "adjustment": "raw",
        "sort": "asc"
    }

    print("🔗 Alpaca Params:", params)

    response = requests.get(ALPACA_BASE_URL, headers=headers, params=params)
    response.raise_for_status()
    data = response.json()

    if symbol not in data.get("bars", {}):
        print(f"No data for {symbol}")
        return pd.DataFrame()

    bars = data["bars"][symbol]

    records = [
        {
            "Date": bar["t"],
            "Open": bar["o"],
            "High": bar["h"],
            "Low": bar["l"],
            "Close": bar["c"],
            "Volume": bar["v"]
        }
        for bar in bars
    ]

    df = pd.DataFrame(records)
    df["Date"] = pd.to_datetime(df["Date"])
    df.set_index("Date", inplace=True)

    print(f"Получено {len(df)} записей по {symbol} с Alpaca")
    return df

def fetch_long_history(symbol, start, end, timeframe="1Hour"):

    delta = timedelta(days=29)
    current = start
    frames = []

    while current < end:
        next_end = min(current + delta, end)
        df = fetch_history_alpaca(symbol, current, next_end, timeframe)
        if not df.empty:
            frames.append(df)
        current = next_end

    if frames:
        result = pd.concat(frames).sort_index()
        print(f"[fetch_long_history] Merged {len(frames)} chunks, total rows: {len(result)}")
        return result
    else:
        print("[fetch_long_history] No data retrieved for the requested period")
        return pd.DataFrame()
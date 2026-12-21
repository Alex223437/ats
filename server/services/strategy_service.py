import pandas as pd
from sqlalchemy.orm import Session
from database import get_db
from models.strategy import Strategy
from services.rule_engine import apply_strategy

class StrategyService:
    @staticmethod
    def apply_moving_average_strategy(data: pd.DataFrame, short_window=10, long_window=50):
        if data is None or data.empty:
            return pd.DataFrame()

        if 'Date' not in data.columns:
            if 'date' in data.columns:
                data = data.rename(columns={'date': 'Date'})

        if not isinstance(data.index, pd.DatetimeIndex):
            data['Date'] = pd.to_datetime(data['Date'])
            data = data.set_index('Date')

        if len(data) < long_window:
            long_window = max(len(data) // 2, short_window + 1)

        data['SMA_Short'] = data['Close'].rolling(window=short_window, min_periods=1).mean()
        data['SMA_Long'] = data['Close'].rolling(window=long_window, min_periods=1).mean()

        data['Signal'] = 0
        data.loc[data['SMA_Short'] > data['SMA_Long'], 'Signal'] = 1
        data.loc[data['SMA_Short'] < data['SMA_Long'], 'Signal'] = -1

        data['Buy_Signal'] = (data['Signal'] == 1) & (data['Signal'].shift(1) == -1)
        data['Sell_Signal'] = (data['Signal'] == -1) & (data['Signal'].shift(1) == 1)

        data.dropna(subset=['SMA_Short', 'SMA_Long'], inplace=True)

        return data

    @staticmethod
    def apply_saved_strategy(data: pd.DataFrame, strategy_id: int, db: Session = None):
        """Indicators and buy/sell signals of a saved rule strategy (``services.rule_engine``).

        The same rules as the backtest: ``signal_logic`` is honoured and every indicator
        is scale-free (see the rule engine).
        """
        if data is None or data.empty:
            return pd.DataFrame()

        if db is None:
            db = next(get_db())

        strategy = db.query(Strategy).filter(Strategy.id == strategy_id).first()
        if not strategy:
            return data

        return apply_strategy(data, strategy)

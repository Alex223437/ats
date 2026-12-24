import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import api from '@/services/apiService';
import { fetchUserStocks } from '@/services/stockService';
import { t } from '@/i18n';

/** What the forms of the backtest and the analytics choose from. */
const useStrategiesAndTickers = () => {
  const [strategies, setStrategies] = useState([]);
  const [tickers, setTickers] = useState([]);

  useEffect(() => {
    Promise.all([api.get('/strategies'), fetchUserStocks()])
      .then(([answer, stocks]) => {
        setStrategies(answer.data);
        setTickers(stocks);
      })
      .catch(() => toast.error(t('Could not load your strategies and tickers')));
  }, []);

  return { strategies, tickers };
};

export default useStrategiesAndTickers;

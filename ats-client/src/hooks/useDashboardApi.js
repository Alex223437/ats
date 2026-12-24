import { useEffect, useState } from 'react';
import api from '@/services/apiService';
import { useBrokerApi } from './useBrokerApi';
import { t } from '@/i18n';

/** The answer to a GET request; null while loading and when it failed. */
const useAnswer = (url, ...reasons) => {
  const [state, setState] = useState({ data: null, loading: true });
  useEffect(() => {
    if (!url) return undefined;
    // A slower answer to an earlier question must not replace a newer one.
    let current = true;
    setState({ data: null, loading: true });
    api
      .get(url)
      .then(({ data }) => current && setState({ data, loading: false }))
      .catch(() => current && setState({ data: null, loading: false }));
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, ...reasons]);
  return state;
};

const useDashboardApi = (selectedStock, stocks) => {
  const { checkBroker } = useBrokerApi();
  const [brokerInfo, setBrokerInfo] = useState(null);
  const [loadingBroker, setLoadingBroker] = useState(true);

  const strategies = useAnswer('/strategies');
  const signals = useAnswer('/signals/recent');
  const overview = useAnswer('/stocks/overview', stocks);
  const chart = useAnswer(selectedStock && `/api/data/${selectedStock}`);

  useEffect(() => {
    checkBroker()
      .then(setBrokerInfo)
      .catch(() =>
        setBrokerInfo({
          connected: false,
          error: t('Could not check the account, try again later.'),
        })
      )
      .finally(() => setLoadingBroker(false));
  }, [checkBroker]);

  const running = (strategies.data || [])
    .filter((strategy) => strategy.is_enabled)
    .flatMap((strategy) =>
      strategy.tickers.map((ticker) => ({
        id: `${strategy.id}_${ticker}`,
        title: strategy.title,
        error: strategy.last_error,
        ticker,
        last_signal: strategy.last_signals[ticker],
        holds: strategy.holds[ticker],
      }))
    );

  return {
    loading: {
      strategies: strategies.loading,
      overview: overview.loading,
      broker: loadingBroker,
      signals: signals.loading,
      chart: chart.loading,
    },
    data: {
      running,
      tickerData: overview.data,
      brokerInfo,
      recentSignals: signals.data,
      miniChartData: chart.data?.data || [],
    },
    setBrokerInfo,
  };
};

export default useDashboardApi;

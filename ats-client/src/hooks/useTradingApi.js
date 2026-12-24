import { useCallback, useEffect, useRef, useState } from 'react';
import api from '@/services/apiService';
import { reasonOf } from '@/utils/errors';
import { t } from '@/i18n';

// A market order fills a moment after it was sent.
const FILLED_AFTER = 2500;

/** The connected account with its positions and latest orders. */
const useTradingApi = () => {
  // null until checked, then { connected, paper, error }.
  const [broker, setBroker] = useState(null);
  const [orders, setOrders] = useState(null);
  const [positions, setPositions] = useState(null);
  const timer = useRef(null);

  const load = useCallback(async () => {
    const [latest, held] = await Promise.all([api.get('/orders'), api.get('/trades')]);
    setOrders(latest.data);
    setPositions(held.data);
  }, []);

  /** After an order: now, and once more when it had time to fill. */
  const refresh = useCallback(async () => {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => load().catch(() => {}), FILLED_AFTER);
    await load();
  }, [load]);

  useEffect(() => {
    const start = async () => {
      try {
        const { data } = await api.get('/user/brokers/alpaca/check');
        if (data.connected) await load();
        setBroker(data);
      } catch (error) {
        // 404: no account has been connected yet, which is not an error.
        const missing = error.response?.status === 404;
        setBroker({
          connected: false,
          error: missing ? '' : reasonOf(error, t('Could not reach the server, try again later.')),
        });
      }
    };
    start();
    return () => clearTimeout(timer.current);
  }, [load]);

  return {
    broker,
    orders,
    positions,
    refresh,
    cancelOrder: (id) => api.delete(`/orders/${id}`),
    closePosition: (symbol) => api.delete(`/trades/${symbol}`),
  };
};

export default useTradingApi;

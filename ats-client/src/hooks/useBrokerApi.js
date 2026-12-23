import { useCallback } from 'react';
import api from '@/services/apiService';

const ALPACA = '/user/brokers/alpaca';

/** The connected Alpaca account. */
export const useBrokerApi = () => {
  /** Its state, or null when no account is connected. `connected` is false if its keys fail. */
  const checkBroker = useCallback(async () => {
    try {
      return (await api.get(`${ALPACA}/check`)).data;
    } catch (error) {
      if (error.response?.status === 404) return null;
      throw error;
    }
  }, []);

  /** Connects an account or replaces the keys of the connected one. */
  const connectBroker = useCallback(
    (keys) => api.post('/user/brokers', { broker: 'alpaca', ...keys }),
    []
  );

  const disconnectBroker = useCallback(() => api.delete(ALPACA), []);

  return { checkBroker, connectBroker, disconnectBroker };
};

export default useBrokerApi;

import { useCallback, useState } from 'react';
import api from '@/services/apiService';

const at = (id, action = '') => `/strategies/${id}${action}`;

/** The strategies of the user and what can be done with them; a refusal is thrown. */
const useStrategyApi = () => {
  const [strategies, setStrategies] = useState([]);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const { data } = await api.get('/strategies');
      setStrategies(data);
      return data;
    } finally {
      setLoading(false);
    }
  }, []);

  /** Saves the settings and the tickers of a new or an existing strategy. */
  const save = async (id, settings, tickers) => {
    const { data } = id ? await api.put(at(id), settings) : await api.post('/strategies', settings);
    await api.post(at(data.id, '/tickers'), { tickers });
    return data;
  };

  return {
    strategies,
    loading,
    refresh,
    save,
    remove: (id) => api.delete(at(id)),
    start: (id) => api.put(at(id, '/enable')),
    stop: (id) => api.put(at(id, '/disable')),
    train: (id) => api.post(at(id, '/train')),
    deleteNetwork: (id) => api.delete(at(id, '/model')),
    fetchLogs: async (id) => (await api.get(at(id, '/logs'))).data,
  };
};

export default useStrategyApi;

import api from './apiService';

export const placeOrder = async (order) => (await api.post('/orders', order)).data;

/** What a new strategy starts with (Settings, Trading defaults). */
export const fetchTradingPreferences = async () => (await api.get('/settings/trading')).data;

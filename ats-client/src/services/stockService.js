import api from './apiService';

/** The tickers of the watchlist, in the order they were added. */
export const fetchUserStocks = async () => (await api.get('/users/me/stocks/')).data.stocks;

export const addUserStock = (ticker) =>
  api.post('/users/me/stocks/add', null, { params: { ticker } });

export const removeUserStock = (ticker) =>
  api.delete('/users/me/stocks/remove', { params: { ticker } });

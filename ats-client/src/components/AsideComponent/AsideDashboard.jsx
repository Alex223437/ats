import { useMemo, useState } from 'react';
import { Plus, X } from 'lucide-react';
import { toast } from 'react-hot-toast';
import { addUserStock, removeUserStock } from '@/services/stockService';
import { reasonOf } from '@/utils/errors';
import { isTicker, suggestTickers, tickerName } from '@/utils/tickers';
import Card from '@/components/ui/Card';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import { t } from '@/i18n';
import './AsideLayout.scss';

/** The watchlist: tickers the dashboard, the strategies and the backtests work with. */
const AsideDashboard = ({ stocks, setStocks, selectedStock, setSelectedStock, loading }) => {
  const [newStock, setNewStock] = useState('');

  const suggestions = useMemo(() => suggestTickers(newStock), [newStock]);

  const addStock = async (raw) => {
    const ticker = raw.toUpperCase().trim();
    if (!ticker) return;
    if (stocks.includes(ticker))
      return toast.error(t('{ticker} is already in your watchlist', { ticker }));
    if (!isTicker(ticker))
      return toast.error(t('No ticker {ticker} in the list of US stocks and ETFs', { ticker }));
    try {
      await addUserStock(ticker);
      setStocks((prev) => [...prev, ticker]);
      if (!selectedStock) setSelectedStock(ticker);
      setNewStock('');
      toast.success(t('{ticker} added to your watchlist', { ticker }));
    } catch (err) {
      toast.error(reasonOf(err, t('Could not add {ticker}', { ticker })));
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    addStock(newStock);
  };

  const handleRemove = async (ticker) => {
    try {
      await removeUserStock(ticker);
    } catch (err) {
      toast.error(reasonOf(err, t('Could not remove {ticker}', { ticker })));
      return;
    }
    const others = (list) => list.filter((stock) => stock !== ticker);
    setStocks(others);
    if (selectedStock === ticker) setSelectedStock(others(stocks)[0] || '');
    toast.success(t('{ticker} removed from your watchlist', { ticker }));
  };

  return (
    <Card
      className="watchlist"
      title={t('Watchlist')}
      hint={t('Tickers you follow. The chart, the market overview and your strategies use them.')}
    >
      {loading ? (
        <SkeletonBlock rows={4} />
      ) : stocks.length === 0 ? (
        <p className="watchlist__empty">
          {t('Tickers you want to follow, for example SPY for the S&P 500 or AAPL for Apple.')}
        </p>
      ) : (
        <ul className="watchlist__list">
          {stocks.map((stock) => (
            <li
              key={stock}
              className={`watchlist__row${selectedStock === stock ? ' is-selected' : ''}`}
            >
              <button
                type="button"
                className="watchlist__select"
                onClick={() => setSelectedStock(stock)}
                aria-pressed={selectedStock === stock}
              >
                <span className="ticker">{stock}</span>
                <span className="watchlist__name" title={tickerName(stock)}>
                  {tickerName(stock)}
                </span>
              </button>
              <button
                type="button"
                className="icon-btn watchlist__remove"
                onClick={() => handleRemove(stock)}
                aria-label={t('Remove {stock} from the watchlist', { stock })}
                title={t('Remove')}
              >
                <X aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}

      <form className="watchlist__form" onSubmit={handleSubmit} autoComplete="off">
        <label htmlFor="watchlist-add" className="visually-hidden">
          {t('Add a ticker')}
        </label>
        <input
          id="watchlist-add"
          type="text"
          placeholder={t('Ticker or company')}
          value={newStock}
          onChange={(e) => setNewStock(e.target.value.toUpperCase())}
        />
        <button
          type="submit"
          className="btn btn--secondary"
          aria-label={t('Add ticker')}
          disabled={!newStock.trim()}
        >
          <Plus aria-hidden="true" />
        </button>
        {suggestions.length > 0 && (
          <ul className="suggestions" role="listbox">
            {suggestions.map((s) => (
              <li key={s.ticker}>
                <button type="button" onClick={() => addStock(s.ticker)}>
                  <span className="ticker">{s.ticker}</span>
                  <span className="suggestions__name">{s.name}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </form>
    </Card>
  );
};

export default AsideDashboard;

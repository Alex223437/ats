import { useMemo, useState } from 'react';
import { Plus, X } from 'lucide-react';
import { toast } from 'react-hot-toast';
import { addUserStock, removeUserStock } from '@/services/stockService';
import allTickers from '@/data/tickers.json';
import Card from '@/components/ui/Card';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import './AsideLayout.scss';

const names = new Map(allTickers.map((t) => [t.ticker, t.name]));

/** The watchlist: tickers the dashboard, the strategies and the backtests work with. */
const AsideDashboard = ({ stocks, setStocks, selectedStock, setSelectedStock, loading }) => {
  const [newStock, setNewStock] = useState('');

  const suggestions = useMemo(() => {
    const value = newStock.trim().toUpperCase();
    if (value.length < 1 || names.get(value)) return [];
    return allTickers.filter((t) => t.ticker.startsWith(value)).slice(0, 8);
  }, [newStock]);

  const addStock = async (raw) => {
    const ticker = raw.toUpperCase().trim();
    if (!ticker) return;
    if (stocks.includes(ticker)) return toast.error(`${ticker} is already in your watchlist`);
    if (!names.has(ticker)) return toast.error(`No ticker ${ticker} in the list of US stocks and ETFs`);
    try {
      await addUserStock(ticker);
      setStocks((prev) => [...prev, ticker]);
      if (!selectedStock) setSelectedStock(ticker);
      setNewStock('');
      toast.success(`${ticker} added to your watchlist`);
    } catch {
      toast.error(`Could not add ${ticker}`);
    }
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    addStock(newStock);
  };

  const handleRemove = async (ticker) => {
    await removeUserStock(ticker);
    setStocks((prev) => prev.filter((t) => t !== ticker));
    if (selectedStock === ticker) setSelectedStock(stocks.find((t) => t !== ticker) || '');
    toast.success(`${ticker} removed from your watchlist`);
  };

  return (
    <Card
      className="watchlist"
      title="Watchlist"
      hint="Tickers you follow. The chart, the market overview and your strategies use them."
    >
      {loading ? (
        <SkeletonBlock rows={4} />
      ) : stocks.length === 0 ? (
        <p className="watchlist__empty">Add a ticker, for example SPY for the S&amp;P 500 or AAPL for Apple.</p>
      ) : (
        <ul className="watchlist__list">
          {stocks.map((stock) => (
            <li key={stock} className={`watchlist__row${selectedStock === stock ? ' is-selected' : ''}`}>
              <button
                type="button"
                className="watchlist__select"
                onClick={() => setSelectedStock(stock)}
                aria-pressed={selectedStock === stock}
              >
                <span className="ticker">{stock}</span>
                <span className="watchlist__name">{names.get(stock) || ''}</span>
              </button>
              <button
                type="button"
                className="icon-btn watchlist__remove"
                onClick={() => handleRemove(stock)}
                aria-label={`Remove ${stock} from the watchlist`}
                title="Remove"
              >
                <X aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}

      <form className="watchlist__form" onSubmit={handleSubmit} autoComplete="off">
        <label htmlFor="watchlist-add" className="visually-hidden">
          Add a ticker
        </label>
        <input
          id="watchlist-add"
          type="text"
          placeholder="Add ticker"
          value={newStock}
          onChange={(e) => setNewStock(e.target.value.toUpperCase())}
        />
        <button type="submit" className="btn btn--secondary" aria-label="Add ticker" disabled={!newStock.trim()}>
          <Plus aria-hidden="true" />
        </button>
        {suggestions.length > 0 && (
          <ul className="watchlist__suggestions" role="listbox">
            {suggestions.map((s) => (
              <li key={s.ticker}>
                <button type="button" onClick={() => addStock(s.ticker)}>
                  <span className="ticker">{s.ticker}</span>
                  <span className="watchlist__name">{s.name}</span>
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

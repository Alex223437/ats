import allTickers from '@/data/tickers.json';

const names = new Map(allTickers.map((t) => [t.ticker, t.name]));
const stocks = [...names].map(([ticker, name]) => ({ ticker, name })); // the list repeats some

export const isTicker = (ticker) => names.has(ticker);

/** SPY -> SPDR S&P 500 ETF Trust; '' for a ticker that is not in the list. */
export const tickerName = (ticker) => names.get(ticker) || '';

/**
 * Stocks for what is being typed: tickers that start with it, then companies whose name has
 * a word that starts with it, so "apple" finds AAPL. Nothing when only the typed ticker is left.
 */
export const suggestTickers = (text, limit = 8) => {
  const value = text.trim().toUpperCase();
  if (!value) return [];
  const found = stocks.filter((t) => t.ticker.startsWith(value)).slice(0, limit);
  if (value.length > 2 && found.length < limit) {
    const named = stocks.filter(
      (t) => !t.ticker.startsWith(value) && ` ${t.name.toUpperCase()}`.includes(` ${value}`)
    );
    found.push(...named.slice(0, limit - found.length));
  }
  return found.length === 1 && found[0].ticker === value ? [] : found;
};

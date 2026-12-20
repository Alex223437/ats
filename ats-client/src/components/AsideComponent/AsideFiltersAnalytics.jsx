import { useState } from 'react';
import useStrategiesAndTickers from '@/hooks/useStrategiesAndTickers';

/** One row of filters above the analytics. */
const AsideFiltersAnalytics = ({ onApply }) => {
  const [strategyId, setStrategyId] = useState('');
  const [ticker, setTicker] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  const { strategies, tickers } = useStrategiesAndTickers();

  const apply = (values) =>
    onApply?.({
      strategyId: values.strategyId || undefined,
      strategy_id: values.strategyId || undefined,
      ticker: values.ticker || undefined,
      startDate: values.startDate || undefined,
      endDate: values.endDate || undefined,
    });

  const handleSubmit = (e) => {
    e.preventDefault();
    apply({ strategyId, ticker, startDate, endDate });
  };

  const reset = () => {
    setStrategyId('');
    setTicker('');
    setStartDate('');
    setEndDate('');
    apply({});
  };

  const filtered = strategyId || ticker || startDate || endDate;

  return (
    <form className="filters" onSubmit={handleSubmit} aria-label="Filters">
      <select aria-label="Strategy" value={strategyId} onChange={(e) => setStrategyId(e.target.value)}>
        <option value="">All strategies</option>
        {(strategies || []).map((s) => (
          <option key={s.id} value={s.id}>
            {s.title}
          </option>
        ))}
      </select>
      <select aria-label="Ticker" value={ticker} onChange={(e) => setTicker(e.target.value)}>
        <option value="">All tickers</option>
        {(tickers?.stocks || []).map((t) => (
          <option key={t} value={t}>
            {t}
          </option>
        ))}
      </select>
      <input type="date" aria-label="From" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
      <input type="date" aria-label="To" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
      <button type="submit" className="btn btn--secondary">
        Apply
      </button>
      {filtered && (
        <button type="button" className="btn btn--ghost" onClick={reset}>
          Reset
        </button>
      )}
    </form>
  );
};

export default AsideFiltersAnalytics;

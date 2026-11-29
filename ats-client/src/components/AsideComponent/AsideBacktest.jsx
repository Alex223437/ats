import React, { useState } from 'react';
import AsideLayout from './AsideLayout';
import useStrategiesAndTickers from '@/hooks/useStrategiesAndTickers';

const AsideBacktest = ({ onRun, mode, setMode }) => {
  const [strategyId, setStrategyId] = useState('');
  const [compareStrategyId, setCompareStrategyId] = useState('');
  const [ticker, setTicker] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  const { strategies, tickers } = useStrategiesAndTickers();

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!ticker || !startDate || !endDate) return;

    if (mode === 'single') {
      if (!strategyId) return;
      onRun?.({
        strategy_id: parseInt(strategyId),
        ticker,
        parameters: {},
        start_date: startDate,
        end_date: endDate,
      }, strategies);
    } else if (mode === 'compare') {
      if (!strategyId || !compareStrategyId || strategyId === compareStrategyId) return;
      onRun?.({
        strategy_ids: [parseInt(strategyId), parseInt(compareStrategyId)],
        ticker,
        parameters: {},
        start_date: startDate,
        end_date: endDate,
      }, strategies);
    }
  };

  return (
    <AsideLayout title="Backtest">
      <div className="toggle-group">
        <button
          type="button"
          className={mode === 'single' ? 'active' : ''}
          onClick={() => setMode('single')}
        >
          Backtest
        </button>
        <button
          type="button"
          className={mode === 'compare' ? 'active' : ''}
          onClick={() => setMode('compare')}
        >
          Compare Strategies
        </button>
      </div>

      <form className="aside__form" onSubmit={handleSubmit}>
        <select value={strategyId} onChange={(e) => setStrategyId(e.target.value)} required>
          <option value="">Select Strategy</option>
          {strategies.map((s) => (
            <option key={s.id} value={s.id}>{s.title}</option>
          ))}
        </select>

        {mode === 'compare' && (
          <select value={compareStrategyId} onChange={(e) => setCompareStrategyId(e.target.value)} required>
            <option value="">Select Strategy to Compare</option>
            {strategies
              .filter((s) => s.id.toString() !== strategyId)
              .map((s) => (
                <option key={s.id} value={s.id}>{s.title}</option>
              ))}
          </select>
        )}

        <select value={ticker} onChange={(e) => setTicker(e.target.value)} required>
          <option value="">Select Ticker</option>
          {tickers.stocks?.map((t) => (
            <option key={t} value={t}>{t}</option>
          ))}
        </select>

        <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} required />
        <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} required />

        <button type="submit" className="aside__form__submit">
          {mode === 'single' ? 'Run Backtest' : 'Compare Strategies'}
        </button>
      </form>
    </AsideLayout>
  );
};

export default AsideBacktest;
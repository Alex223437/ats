import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Play } from 'lucide-react';
import useStrategiesAndTickers from '@/hooks/useStrategiesAndTickers';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Segmented from '@/components/ui/Segmented';

const iso = (d) => d.toISOString().slice(0, 10);
const yearsAgo = (years) => {
  const d = new Date();
  d.setMonth(d.getMonth() - Math.round(years * 12));
  return iso(d);
};

const PERIODS = [
  { value: '0.5', label: '6M' },
  { value: '1', label: '1Y' },
  { value: '2', label: '2Y' },
  { value: '5', label: '5Y' },
];

/** What to replay: strategy, ticker and period. */
const AsideBacktest = ({ onRun, running }) => {
  const [strategyId, setStrategyId] = useState('');
  const [ticker, setTicker] = useState('');
  const [period, setPeriod] = useState('1');
  const [startDate, setStartDate] = useState(yearsAgo(1));
  const [endDate, setEndDate] = useState(iso(new Date()));

  const { strategies, tickers } = useStrategiesAndTickers();
  const stockList = tickers?.stocks || [];

  const choosePeriod = (value) => {
    setPeriod(value);
    setStartDate(yearsAgo(Number(value)));
    setEndDate(iso(new Date()));
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!strategyId || !ticker || !startDate || !endDate) return;
    onRun?.({
      strategy_id: parseInt(strategyId, 10),
      ticker,
      parameters: {},
      start_date: startDate,
      end_date: endDate,
    });
  };

  return (
    <Card as="form" className="backtest-form" title="Replay" onSubmit={handleSubmit}>
      <div className="backtest-form__fields">
        <Field label="Strategy" htmlFor="bt-strategy">
          <select id="bt-strategy" value={strategyId} onChange={(e) => setStrategyId(e.target.value)} required>
            <option value="">Pick a strategy</option>
            {(strategies || []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
          {strategies?.length === 0 && (
            <p className="field__help">
              No strategies yet. <Link to="/strategy" className="link">Create one</Link> first.
            </p>
          )}
        </Field>

        <Field label="Ticker" htmlFor="bt-ticker">
          <select id="bt-ticker" value={ticker} onChange={(e) => setTicker(e.target.value)} required>
            <option value="">Pick a ticker</option>
            {stockList.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </Field>

        <Field label="Period">
          <Segmented block size="sm" label="Period" options={PERIODS} value={period} onChange={choosePeriod} />
          <div className="backtest-form__dates">
            <label className="backtest-form__date">
              <span>From</span>
              <input
                type="date"
                value={startDate}
                onChange={(e) => {
                  setStartDate(e.target.value);
                  setPeriod('');
                }}
                required
              />
            </label>
            <label className="backtest-form__date">
              <span>To</span>
              <input
                type="date"
                value={endDate}
                onChange={(e) => {
                  setEndDate(e.target.value);
                  setPeriod('');
                }}
                required
              />
            </label>
          </div>
        </Field>
      </div>

      <button type="submit" className="btn btn--primary btn--block backtest-form__run" disabled={running}>
        <Play aria-hidden="true" />
        {running ? 'Running…' : 'Run backtest'}
      </button>
      <p className="field__help backtest-form__note">Runs on past prices only, nothing goes to the broker.</p>
    </Card>
  );
};

export default AsideBacktest;

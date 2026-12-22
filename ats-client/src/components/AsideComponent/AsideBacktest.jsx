import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Play } from 'lucide-react';
import useStrategiesAndTickers from '@/hooks/useStrategiesAndTickers';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Segmented from '@/components/ui/Segmented';
import { MAX_STRATEGIES } from '../BacktestComponents/backtestText';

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

/** What to replay: strategies, ticker, period and trading costs. */
const AsideBacktest = ({ onRun, running }) => {
  const [strategyIds, setStrategyIds] = useState([]);
  const [slippage, setSlippage] = useState('0.05');
  const [allowShort, setAllowShort] = useState(false);
  const [ticker, setTicker] = useState('');
  const [period, setPeriod] = useState('1');
  const [startDate, setStartDate] = useState(yearsAgo(1));
  const [endDate, setEndDate] = useState(iso(new Date()));

  const { strategies, tickers } = useStrategiesAndTickers();
  const stockList = tickers?.stocks || [];

  const toggleStrategy = (id) =>
    setStrategyIds((ids) => (ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id]));

  const choosePeriod = (value) => {
    setPeriod(value);
    setStartDate(yearsAgo(Number(value)));
    setEndDate(iso(new Date()));
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!strategyIds.length || !ticker || !startDate || !endDate) return;
    onRun?.({
      strategy_ids: strategyIds,
      ticker,
      start_date: startDate,
      end_date: endDate,
      allow_short: allowShort,
      slippage_bps: Number(slippage) * 100,
    });
  };

  return (
    <Card as="form" className="backtest-form" title="Replay" onSubmit={handleSubmit}>
      <div className="backtest-form__fields">
        <Field
          label="Strategies"
          hint={`Pick up to ${MAX_STRATEGIES} to compare them on the same days. Buy and hold is always included.`}
        >
          <div className="backtest-form__strategies" role="group" aria-label="Strategies">
            {(strategies || []).map((s) => {
              const checked = strategyIds.includes(s.id);
              return (
                <label className="check" key={s.id}>
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={!checked && strategyIds.length >= MAX_STRATEGIES}
                    onChange={() => toggleStrategy(s.id)}
                  />
                  {s.title}
                </label>
              );
            })}
          </div>
          {strategies?.length === 0 && (
            <p className="field__help">
              No strategies yet.{' '}
              <Link to="/strategy" className="link">
                Create one
              </Link>{' '}
              first.
            </p>
          )}
        </Field>

        <Field label="Ticker" htmlFor="bt-ticker">
          <select
            id="bt-ticker"
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            required
          >
            <option value="">Pick a ticker</option>
            {stockList.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </Field>

        <Field label="Period">
          <Segmented
            block
            size="sm"
            label="Period"
            options={PERIODS}
            value={period}
            onChange={choosePeriod}
          />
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

        <Field
          label="Slippage per order"
          htmlFor="bt-slippage"
          hint="How much worse than the quoted price an order fills. 0.05% suits large stocks and ETFs."
        >
          <div className="input-unit">
            <input
              id="bt-slippage"
              type="number"
              min="0"
              max="2"
              step="0.01"
              required
              value={slippage}
              onChange={(e) => setSlippage(e.target.value)}
            />
            <span className="input-unit__text">%</span>
          </div>
        </Field>

        <label className="check">
          <input
            type="checkbox"
            checked={allowShort}
            onChange={(e) => setAllowShort(e.target.checked)}
          />
          Bet on falls too (short selling)
        </label>
      </div>

      <button
        type="submit"
        className="btn btn--primary btn--block backtest-form__run"
        disabled={running || !strategyIds.length}
      >
        <Play aria-hidden="true" />
        {running ? 'Running…' : 'Run backtest'}
      </button>
      <p className="field__help backtest-form__note">
        Runs on past prices only, nothing goes to the broker.
      </p>
    </Card>
  );
};

export default AsideBacktest;

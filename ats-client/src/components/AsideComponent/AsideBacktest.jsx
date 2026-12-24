import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Play } from 'lucide-react';
import useStrategiesAndTickers from '@/hooks/useStrategiesAndTickers';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Segmented from '@/components/ui/Segmented';
import { MAX_STRATEGIES } from '../BacktestComponents/backtestText';
import { t } from '@/i18n';
import T from '@/i18n/T';

const iso = (d) => d.toISOString().slice(0, 10);
const yearsAgo = (years) => {
  const d = new Date();
  d.setMonth(d.getMonth() - Math.round(years * 12));
  return iso(d);
};

const PERIODS = [
  { value: '0.5', label: '6M' },
  { value: '1', label: t('1Y') },
  { value: '2', label: t('2Y') },
  { value: '5', label: t('5Y') },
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

  const { strategies, tickers: stockList } = useStrategiesAndTickers();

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
    <Card
      as="form"
      className="side-form split__side--sticky"
      title={t('Replay')}
      onSubmit={handleSubmit}
    >
      <div className="side-form__fields">
        <Field
          label={t('Strategies')}
          hint={t(
            'Pick up to {max} to compare them on the same days. Buy and hold is always included.',
            { max: MAX_STRATEGIES }
          )}
        >
          <div className="backtest-form__strategies" role="group" aria-label={t('Strategies')}>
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
              <T
                text="No strategies yet. {link} first."
                link={
                  <Link to="/strategy" className="link">
                    {t('Create one')}
                  </Link>
                }
              />
            </p>
          )}
        </Field>

        <Field label={t('Ticker')} htmlFor="bt-ticker">
          <select
            id="bt-ticker"
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            required
          >
            <option value="">{t('Pick a ticker')}</option>
            {stockList.map((stock) => (
              <option key={stock} value={stock}>
                {stock}
              </option>
            ))}
          </select>
        </Field>

        <Field label={t('Period')}>
          <Segmented
            block
            label={t('Period')}
            options={PERIODS}
            value={period}
            onChange={choosePeriod}
          />
          <div className="backtest-form__dates">
            <label className="backtest-form__date">
              <span>{t('From')}</span>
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
              <span>{t('To')}</span>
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
          label={t('Slippage per order')}
          htmlFor="bt-slippage"
          hint={t(
            'How much worse than the quoted price an order fills. 0.05% suits large stocks and ETFs.'
          )}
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
          {t('Bet on falls too (short selling)')}
        </label>
      </div>

      <button
        type="submit"
        className="btn btn--primary btn--block side-form__submit"
        disabled={running || !strategyIds.length}
      >
        <Play aria-hidden="true" />
        {running ? t('Running…') : t('Run backtest')}
      </button>
    </Card>
  );
};

export default AsideBacktest;

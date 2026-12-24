import { useState } from 'react';
import useStrategiesAndTickers from '@/hooks/useStrategiesAndTickers';
import Field from '@/components/ui/Field';
import { t } from '@/i18n';

const EMPTY = { strategyId: '', ticker: '', startDate: '', endDate: '' };

/** One row of filters above the analytics. */
const AsideFiltersAnalytics = ({ onApply, applied }) => {
  const [values, setValues] = useState(EMPTY);
  const { strategies, tickers } = useStrategiesAndTickers();

  const change = (name) => (e) => setValues((prev) => ({ ...prev, [name]: e.target.value }));

  const apply = ({ strategyId, ticker, startDate, endDate }) =>
    onApply({
      strategy_id: strategyId || undefined,
      ticker: ticker || undefined,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
    });

  const handleSubmit = (e) => {
    e.preventDefault();
    apply(values);
  };

  const reset = () => {
    setValues(EMPTY);
    apply(EMPTY);
  };

  const chosen = Object.values(values).some(Boolean);

  return (
    <form className="card filters" onSubmit={handleSubmit} aria-label={t('Filters')}>
      <Field label={t('Strategy')} htmlFor="filter-strategy" className="filters__strategy">
        <select id="filter-strategy" value={values.strategyId} onChange={change('strategyId')}>
          <option value="">{t('All strategies')}</option>
          {strategies.map((s) => (
            <option key={s.id} value={s.id}>
              {s.title}
            </option>
          ))}
        </select>
      </Field>
      <Field label={t('Ticker')} htmlFor="filter-ticker" className="filters__ticker">
        <select id="filter-ticker" value={values.ticker} onChange={change('ticker')}>
          <option value="">{t('All tickers')}</option>
          {tickers.map((ticker) => (
            <option key={ticker} value={ticker}>
              {ticker}
            </option>
          ))}
        </select>
      </Field>
      <Field label={t('From')} htmlFor="filter-from">
        <input
          id="filter-from"
          type="date"
          value={values.startDate}
          onChange={change('startDate')}
        />
      </Field>
      <Field label={t('To')} htmlFor="filter-to">
        <input id="filter-to" type="date" value={values.endDate} onChange={change('endDate')} />
      </Field>
      <div className="filters__actions">
        <button type="submit" className="btn btn--secondary" disabled={!chosen && !applied}>
          {t('Apply')}
        </button>
        <button
          type="button"
          className="btn btn--ghost"
          onClick={reset}
          disabled={!chosen && !applied}
        >
          {t('Reset')}
        </button>
      </div>
    </form>
  );
};

export default AsideFiltersAnalytics;

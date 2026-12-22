import { useState } from 'react';
import useStrategiesAndTickers from '@/hooks/useStrategiesAndTickers';
import Field from '@/components/ui/Field';

const EMPTY = { strategyId: '', ticker: '', startDate: '', endDate: '' };

/** One row of filters above the analytics. */
const AsideFiltersAnalytics = ({ onApply, applied }) => {
  const [values, setValues] = useState(EMPTY);
  const { strategies, tickers } = useStrategiesAndTickers();

  const change = (name) => (e) => setValues((prev) => ({ ...prev, [name]: e.target.value }));

  const apply = ({ strategyId, ticker, startDate, endDate }) =>
    onApply?.({
      strategyId: strategyId || undefined,
      strategy_id: strategyId || undefined,
      ticker: ticker || undefined,
      startDate: startDate || undefined,
      endDate: endDate || undefined,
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
    <form className="card filters" onSubmit={handleSubmit} aria-label="Filters">
      <Field label="Strategy" htmlFor="filter-strategy" className="filters__strategy">
        <select id="filter-strategy" value={values.strategyId} onChange={change('strategyId')}>
          <option value="">All strategies</option>
          {(strategies || []).map((s) => (
            <option key={s.id} value={s.id}>
              {s.title}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Ticker" htmlFor="filter-ticker" className="filters__ticker">
        <select id="filter-ticker" value={values.ticker} onChange={change('ticker')}>
          <option value="">All tickers</option>
          {(tickers?.stocks || []).map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
      </Field>
      <Field label="From" htmlFor="filter-from">
        <input
          id="filter-from"
          type="date"
          value={values.startDate}
          onChange={change('startDate')}
        />
      </Field>
      <Field label="To" htmlFor="filter-to">
        <input id="filter-to" type="date" value={values.endDate} onChange={change('endDate')} />
      </Field>
      <div className="filters__actions">
        <button type="submit" className="btn btn--secondary" disabled={!chosen && !applied}>
          Apply
        </button>
        <button
          type="button"
          className="btn btn--ghost"
          onClick={reset}
          disabled={!chosen && !applied}
        >
          Reset
        </button>
      </div>
    </form>
  );
};

export default AsideFiltersAnalytics;

import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Check } from 'lucide-react';
import { BACKTEST_DONE_KEY } from '@/utils/onboarding';
import { t } from '@/i18n';

const HIDDEN_KEY = 'ats.gettingStarted.hidden';

const read = (key) => {
  try {
    return localStorage.getItem(key) === '1';
  } catch {
    return false;
  }
};

/** Opens the page of a step, or puts the cursor where the step is done on this page. */
const StepAction = ({ to, focus, label }) =>
  to ? (
    <Link to={to} className="btn btn--secondary btn--sm">
      {label}
    </Link>
  ) : (
    <button
      type="button"
      className="btn btn--secondary btn--sm"
      onClick={() => document.getElementById(focus)?.focus()}
    >
      {label}
    </button>
  );

/** First steps for a new user, each done step checked off from the data the dashboard has. */
const GettingStarted = ({ ready, brokerConnected, hasTickers, hasRunningStrategy }) => {
  const [hidden, setHidden] = useState(() => read(HIDDEN_KEY));
  const backtested = read(BACKTEST_DONE_KEY);

  const steps = [
    {
      done: brokerConnected,
      title: t('Connect your Alpaca paper account'),
      text: t(
        'ATS trades through Alpaca. A paper account uses virtual money, nothing real is at risk.'
      ),
      action: { to: '/settings', label: t('Open settings') },
    },
    {
      done: hasTickers,
      title: t('Add tickers to your watchlist'),
      text: t('The chart, your strategies and the backtests work with these tickers.'),
      action: { focus: 'watchlist-add', label: t('Add a ticker') },
    },
    {
      done: backtested,
      title: t('Create a strategy and test it'),
      text: t(
        'A backtest shows how it would have traded in the past, next to simply holding the stock.'
      ),
      // With a strategy already running, only the test of it is missing.
      action: hasRunningStrategy
        ? { to: '/backtest', label: t('Test it') }
        : { to: '/strategy', label: t('Create a strategy') },
    },
    {
      done: hasRunningStrategy,
      title: t('Start the strategy'),
      text: t('It checks your tickers on a schedule and tells you when its rules are met.'),
      action: { to: '/strategy', label: t('Go to strategies') },
    },
  ];

  const doneCount = steps.filter((s) => s.done).length;
  if (!ready || hidden || doneCount === steps.length) return null;

  const hide = () => {
    try {
      localStorage.setItem(HIDDEN_KEY, '1');
    } catch {
      /* storage unavailable: hide for this visit only */
    }
    setHidden(true);
  };

  return (
    <section className="card getting-started" aria-labelledby="getting-started-title">
      <div className="card__header">
        <div>
          <h2 id="getting-started-title" className="card__title">
            {t('Getting started')}
          </h2>
          <p className="card__subtitle">
            {t('{done} of {all} done', { done: doneCount, all: steps.length })}
          </p>
        </div>
        <div className="card__actions">
          <button type="button" className="btn btn--ghost btn--sm" onClick={hide}>
            {t('Hide')}
          </button>
        </div>
      </div>
      <ol className="getting-started__steps">
        {steps.map((step, index) => (
          <li key={step.title} className={`getting-started__step${step.done ? ' is-done' : ''}`}>
            <span className="getting-started__marker" aria-hidden="true">
              {step.done ? <Check /> : index + 1}
            </span>
            <div className="getting-started__body">
              <p className="getting-started__title">
                {step.title}
                {step.done && <span className="visually-hidden"> {t('(done)')}</span>}
              </p>
              {!step.done && (
                <>
                  <p className="getting-started__text">{step.text}</p>
                  <StepAction {...step.action} />
                </>
              )}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
};

export default GettingStarted;

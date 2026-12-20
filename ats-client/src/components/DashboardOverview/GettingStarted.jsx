import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Check } from 'lucide-react';
import { BACKTEST_DONE_KEY } from '@/utils/onboarding';

const HIDDEN_KEY = 'ats.gettingStarted.hidden';

const read = (key) => {
  try {
    return localStorage.getItem(key) === '1';
  } catch {
    return false;
  }
};

/** First steps for a new user, each done step checked off from the data the dashboard has. */
const GettingStarted = ({ ready, brokerConnected, hasTickers, hasRunningStrategy }) => {
  const [hidden, setHidden] = useState(() => read(HIDDEN_KEY));
  const backtested = read(BACKTEST_DONE_KEY);

  const steps = [
    {
      done: brokerConnected,
      title: 'Connect your Alpaca paper account',
      text: 'ATS trades through Alpaca. A paper account trades with virtual money, nothing real is at risk.',
      action: { to: '/settings', label: 'Open settings' },
    },
    {
      done: hasTickers,
      title: 'Add tickers to your watchlist',
      text: 'Use the watchlist on this page. Charts, strategies and backtests work with these tickers.',
    },
    {
      done: hasRunningStrategy,
      title: 'Create a strategy and start it',
      text: 'A strategy checks your tickers on a schedule and tells you when its buy or sell rules are met.',
      action: { to: '/strategy', label: 'Create a strategy' },
    },
    {
      done: backtested,
      title: 'Test a strategy on past prices',
      text: 'A backtest shows how the strategy would have traded before you let it run.',
      action: { to: '/backtest', label: 'Run a backtest' },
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
            Getting started
          </h2>
          <p className="card__subtitle">
            {doneCount} of {steps.length} done
          </p>
        </div>
        <button type="button" className="btn btn--ghost btn--sm" onClick={hide}>
          Hide
        </button>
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
                {step.done && <span className="visually-hidden"> (done)</span>}
              </p>
              <p className="getting-started__text">{step.text}</p>
              {step.action && !step.done && (
                <Link to={step.action.to} className="btn btn--secondary btn--sm">
                  {step.action.label}
                </Link>
              )}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
};

export default GettingStarted;

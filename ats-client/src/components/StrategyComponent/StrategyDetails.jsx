import { Play, Square, ScrollText } from 'lucide-react';
import { toast } from 'react-hot-toast';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import SignalMark from '@/components/ui/SignalMark';
import StatusDot from '@/components/ui/StatusDot';
import RectangleIcon from '@/assets/svg/rectangle.svg?react';
import { dateTime } from '@/utils/format';
import { automationLabel, timeframeLabel } from './strategyText';

/** What the selected strategy is doing, and the buttons to start, stop and read its log. */
const StrategyDetails = ({ strategy, onStart, onStop, onViewLogs }) => {
  if (!strategy) {
    return (
      <Card title="How a strategy works">
        <EmptyState doodle={RectangleIcon} compact />
        <ol className="how-it-works">
          <li>
            <span className="how-it-works__step">1</span>
            Describe when to buy and when to sell with indicator rules, or train a model.
          </li>
          <li>
            <span className="how-it-works__step">2</span>
            Test it on past prices on the Backtest page.
          </li>
          <li>
            <span className="how-it-works__step">3</span>
            Start it. ATS checks your tickers on schedule and records every signal; in fully
            automatic mode it also places the orders.
          </li>
        </ol>
      </Card>
    );
  }

  const running = strategy.is_enabled;
  const tickers = strategy.tickers || [];
  const signals = Object.entries(strategy.last_signals || {});

  const start = () => {
    if (tickers.length === 0) {
      toast.error('Pick at least one ticker and save before starting');
      return;
    }
    onStart(strategy.id);
  };

  return (
    <Card title="Status">
      <StatusDot tone={running ? 'positive' : 'neutral'}>{running ? 'Running' : 'Stopped'}</StatusDot>

      <dl className="facts">
        <div>
          <dt>Tickers</dt>
          <dd className="ticker">{tickers.length ? tickers.join(', ') : '—'}</dd>
        </div>
        {strategy.market_check_frequency && (
          <div>
            <dt>Checks</dt>
            <dd>every {strategy.market_check_frequency.toLowerCase()}</dd>
          </div>
        )}
        {strategy.default_timeframe && (
          <div>
            <dt>Bars</dt>
            <dd>{timeframeLabel(strategy.default_timeframe)}</dd>
          </div>
        )}
        <div>
          <dt>Mode</dt>
          <dd>{automationLabel(strategy.automation_mode)}</dd>
        </div>
        <div>
          <dt>Last check</dt>
          <dd className="tnum">{dateTime(strategy.last_checked)}</dd>
        </div>
      </dl>

      {signals.length > 0 && (
        <ul className="last-signals">
          {signals.map(([ticker, signal]) => (
            <li key={ticker}>
              <span className="ticker">{ticker}</span>
              <SignalMark action={signal} />
            </li>
          ))}
        </ul>
      )}

      <div className="details-actions">
        {running ? (
          <button type="button" className="btn btn--secondary btn--block" onClick={() => onStop(strategy.id)}>
            <Square aria-hidden="true" />
            Stop strategy
          </button>
        ) : (
          <button type="button" className="btn btn--primary btn--block" onClick={start}>
            <Play aria-hidden="true" />
            Start strategy
          </button>
        )}
        <button type="button" className="btn btn--ghost btn--block" onClick={() => onViewLogs(strategy.id)}>
          <ScrollText aria-hidden="true" />
          Signal log
        </button>
      </div>
    </Card>
  );
};

export default StrategyDetails;

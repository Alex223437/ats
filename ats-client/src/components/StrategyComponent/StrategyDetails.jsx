import { Play, Square, ScrollText } from 'lucide-react';
import { toast } from 'react-hot-toast';
import Card from '@/components/ui/Card';
import SignalMark from '@/components/ui/SignalMark';
import StatusDot from '@/components/ui/StatusDot';
import RectangleIcon from '@/assets/svg/rectangle.svg?react';
import { dateTime } from '@/utils/format';
import { automationLabel, frequencyLabel, timeframeLabel } from './strategyText';

const STEPS = [
  'Say when to buy and when to sell with indicator rules, or train a neural network.',
  'Test it on past prices on the Backtest page.',
  'Start it. ATS checks your tickers on schedule and records every signal. In fully automatic mode it also places the orders.',
];

/** What the selected strategy is doing, and the buttons to start, stop and read its log. */
const StrategyDetails = ({ strategy, onStart, onStop, onViewLogs }) => {
  if (!strategy) {
    return (
      <Card
        title="How a strategy works"
        actions={<RectangleIcon className="doodle how-it-works__doodle" aria-hidden="true" />}
      >
        <ol className="how-it-works">
          {STEPS.map((text, index) => (
            <li key={text}>
              <span className="how-it-works__step">{index + 1}</span>
              {text}
            </li>
          ))}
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
      <StatusDot tone={running ? 'positive' : 'neutral'}>
        {running ? 'Running' : 'Stopped'}
      </StatusDot>

      <dl className="facts">
        <div>
          <dt>Tickers</dt>
          <dd className="ticker">{tickers.length ? tickers.join(', ') : '—'}</dd>
        </div>
        {strategy.market_check_frequency && (
          <div>
            <dt>Checks</dt>
            <dd>{frequencyLabel(strategy.market_check_frequency)}</dd>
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
          <button
            type="button"
            className="btn btn--secondary btn--block"
            onClick={() => onStop(strategy.id)}
          >
            <Square aria-hidden="true" />
            Stop strategy
          </button>
        ) : (
          <button type="button" className="btn btn--primary btn--block" onClick={start}>
            <Play aria-hidden="true" />
            Start strategy
          </button>
        )}
        <button
          type="button"
          className="btn btn--ghost btn--block"
          onClick={() => onViewLogs(strategy.id)}
        >
          <ScrollText aria-hidden="true" />
          Signal log
        </button>
      </div>
    </Card>
  );
};

export default StrategyDetails;

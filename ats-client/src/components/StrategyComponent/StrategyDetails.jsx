import { Play, Square, ScrollText } from 'lucide-react';
import Card from '@/components/ui/Card';
import SignalMark from '@/components/ui/SignalMark';
import StatusDot from '@/components/ui/StatusDot';
import RectangleIcon from '@/assets/svg/rectangle.svg?react';
import { dateTime, shares } from '@/utils/format';
import { AUTOMATION_MODES, frequencyLabel, modeOf, timeframeLabel } from './strategyText';
import { fromServer, t } from '@/i18n';

const STEPS = [
  t('Say when to buy and when to sell with indicator rules, or train a neural network.'),
  t('Test it on past prices on the Backtest page.'),
  t(
    'Start it. ATS checks your tickers on schedule and tells you about every signal, or trades for you if you let it.'
  ),
];

/** What the selected strategy is doing, and the buttons to start, stop and read its log. */
const StrategyDetails = ({ strategy, onStart, onStop, onViewLogs }) => {
  if (!strategy) {
    return (
      <Card
        title={t('How a strategy works')}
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
  const signals = Object.entries(strategy.last_signals);
  const holds = Object.entries(strategy.holds);

  return (
    <Card title={t('Status')}>
      <StatusDot tone={running ? 'positive' : 'neutral'}>
        {running ? t('Running') : t('Stopped')}
      </StatusDot>

      {strategy.last_error && <p className="strategy-error">{fromServer(strategy.last_error)}</p>}

      <dl className="facts">
        <div>
          <dt>{t('Tickers')}</dt>
          <dd className="ticker">{tickers.length ? tickers.join(', ') : '—'}</dd>
        </div>
        {strategy.market_check_frequency && (
          <div>
            <dt>{t('Checks')}</dt>
            <dd>{frequencyLabel(strategy.market_check_frequency)}</dd>
          </div>
        )}
        {strategy.default_timeframe && (
          <div>
            <dt>{t('Bars')}</dt>
            <dd>{timeframeLabel(strategy.default_timeframe)}</dd>
          </div>
        )}
        <div>
          <dt>{t('Mode')}</dt>
          <dd>{AUTOMATION_MODES.find((m) => m.value === modeOf(strategy)).label}</dd>
        </div>
        {holds.length > 0 && (
          <div>
            <dt>{t('Holds')}</dt>
            <dd>
              {holds.map(([ticker, amount]) => (
                <span key={ticker} className="holds">
                  {shares(amount)} <span className="ticker">{ticker}</span>
                </span>
              ))}
            </dd>
          </div>
        )}
        <div>
          <dt>{t('Last check')}</dt>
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

      {!running && holds.length > 0 && (
        <p className="field__help">
          {t(
            'It still holds shares. Start it to let it sell them on its next signal, or close the position on the Trading page.'
          )}
        </p>
      )}

      <div className="details-actions">
        {running ? (
          <button
            type="button"
            className="btn btn--secondary btn--block"
            onClick={() => onStop(strategy.id)}
          >
            <Square aria-hidden="true" />
            {t('Stop strategy')}
          </button>
        ) : (
          <button
            type="button"
            className="btn btn--primary btn--block"
            onClick={() => onStart(strategy.id)}
          >
            <Play aria-hidden="true" />
            {t('Start strategy')}
          </button>
        )}
        <button
          type="button"
          className="btn btn--ghost btn--block"
          onClick={() => onViewLogs(strategy.id)}
        >
          <ScrollText aria-hidden="true" />
          {t('Signal log')}
        </button>
      </div>
    </Card>
  );
};

export default StrategyDetails;

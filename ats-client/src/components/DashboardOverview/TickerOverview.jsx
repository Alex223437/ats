import Card from '@/components/ui/Card';
import Hint from '@/components/ui/Hint';
import EmptyState from '@/components/ui/EmptyState';
import SignalMark from '@/components/ui/SignalMark';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import StarIcon from '@/assets/svg/star3.svg?react';
import { money, number } from '@/utils/format';

const TITLE = 'Market overview';
const HINT =
  'The last price of every ticker in your watchlist with two common indicators and the signal they give together.';

const TickerOverview = ({ tickers = [], loading = false }) => {
  const rows = Array.isArray(tickers) ? tickers.filter((t) => t && typeof t === 'object') : [];

  if (loading) {
    return (
      <Card title={TITLE} hint={HINT}>
        <SkeletonBlock rows={5} />
      </Card>
    );
  }

  if (rows.length === 0) {
    return (
      <Card title={TITLE} hint={HINT}>
        <EmptyState doodle={StarIcon} title="Nothing to show yet" compact>
          Add tickers to your watchlist and their prices and indicators appear here.
        </EmptyState>
      </Card>
    );
  }

  return (
    <Card title={TITLE} hint={HINT}>
      <div className="table-scroll">
        <table className="table">
          <thead>
            <tr>
              <th>Ticker</th>
              <th className="num">Price</th>
              <th className="num">
                RSI{' '}
                <Hint>
                  Relative strength index, 0 to 100. Above 70 the price has risen fast and is often
                  read as overbought, below 30 as oversold.
                </Hint>
              </th>
              <th className="num">
                EMA 10{' '}
                <Hint>
                  Average price of the last 10 days, weighted towards the most recent ones. A price
                  above it points to an upward trend.
                </Hint>
              </th>
              <th>Signal</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((t, i) => (
              <tr key={t.symbol || i}>
                <td className="ticker">{t.symbol || '—'}</td>
                <td className="num">{money(t.price)}</td>
                <td className="num">{number(t.rsi, 1)}</td>
                <td className="num">{money(t.ema_10)}</td>
                <td>
                  <SignalMark action={t.signal} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
};

export default TickerOverview;

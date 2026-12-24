import Card from '@/components/ui/Card';
import ColumnTitle from '@/components/ui/ColumnTitle';
import EmptyState from '@/components/ui/EmptyState';
import SignalMark from '@/components/ui/SignalMark';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import StarIcon from '@/assets/svg/star3.svg?react';
import { money, number } from '@/utils/format';
import { t } from '@/i18n';

const TITLE = t('Market overview');
const HINT = t(
  'The latest price of every ticker in your watchlist (up to half an hour old), two common indicators from daily bars, and what the running strategy that watches it said last.'
);

const TickerOverview = ({ tickers = [], watched = 0, loading = false }) => {
  const rows = Array.isArray(tickers) ? tickers.filter((t) => t && typeof t === 'object') : [];
  const priced = rows.some((t) => t.price !== null);

  if (loading) {
    return (
      <Card title={TITLE} hint={HINT}>
        <SkeletonBlock rows={5} />
      </Card>
    );
  }

  if (!priced) {
    return (
      <Card title={TITLE} hint={HINT}>
        {watched > 0 ? (
          <EmptyState doodle={StarIcon} title={t('No prices right now')} compact>
            {t('The price service did not answer. Open the page again in a few minutes.')}
          </EmptyState>
        ) : (
          <EmptyState doodle={StarIcon} title={t('Nothing to show yet')} compact>
            {t('Add tickers to your watchlist, their prices and indicators appear here.')}
          </EmptyState>
        )}
      </Card>
    );
  }

  return (
    <Card title={TITLE} hint={HINT}>
      <div className="table-scroll">
        <table className="table">
          <thead>
            <tr>
              <th>{t('Ticker')}</th>
              <th className="num">{t('Price')}</th>
              <th className="num">
                <ColumnTitle
                  hint={t(
                    'Relative strength index, 0 to 100. Above 70 the price has risen fast and is often read as overbought, below 30 as oversold.'
                  )}
                >
                  RSI
                </ColumnTitle>
              </th>
              <th className="num">
                <ColumnTitle
                  hint={t(
                    'Average price of the last 10 days, weighted towards the most recent ones. A price above it points to an upward trend.'
                  )}
                >
                  EMA 10
                </ColumnTitle>
              </th>
              <th>{t('Signal')}</th>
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

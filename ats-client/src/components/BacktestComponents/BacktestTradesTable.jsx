import { useState } from 'react';
import Card from '@/components/ui/Card';
import ColumnTitle from '@/components/ui/ColumnTitle';
import EmptyState from '@/components/ui/EmptyState';
import Segmented from '@/components/ui/Segmented';
import CircleIcon from '@/assets/svg/circle.svg?react';
import { date, dateTime, label, money, number, ratioPercent, tone } from '@/utils/format';
import { plural, t } from '@/i18n';

const EXITS = {
  signal: t('Sell signal'),
  stop_loss: t('Stop loss'),
  take_profit: t('Take profit'),
  end_of_data: t('End of the period'),
};

/** Every round trip of one strategy, the newest first. */
export default function BacktestTradesTable({ strategies }) {
  const tested = strategies.filter((s) => s.metrics);
  const [chosen, setChosen] = useState(null);
  const strategy = tested.find((s) => s.id === chosen) || tested[0];
  if (!strategy) return null;

  const trades = [...strategy.trades].reverse();
  const when = strategy.timeframe === '1D' ? date : dateTime;
  const total = strategy.metrics.trades;
  const count = plural(total, '{n} round trip', '{n} round trips');
  const subtitle =
    trades.length < total
      ? t('{count}, the last {shown} shown', { count, shown: number(trades.length, 0) })
      : count;
  return (
    <Card title={t('Trades')} subtitle={total ? subtitle : undefined}>
      {tested.length > 1 && (
        <div className="bt-trades__choice">
          <Segmented
            size="sm"
            label={t('Strategy')}
            options={tested.map((s) => ({ value: s.id, label: s.title }))}
            value={strategy.id}
            onChange={setChosen}
          />
        </div>
      )}
      {!trades.length ? (
        <EmptyState doodle={CircleIcon} title={t('No trades')} compact>
          {t('The rules never matched in this period. Try a longer period or other rules.')}
        </EmptyState>
      ) : (
        <div className="table-scroll bt-trades">
          <table className="table">
            <thead>
              <tr>
                <th>
                  <ColumnTitle
                    hint={t(
                      'A long position earns when the price rises, a short one when it falls.'
                    )}
                  >
                    {t('Position')}
                  </ColumnTitle>
                </th>
                <th>{t('Opened')}</th>
                <th className="num">{t('Entry price')}</th>
                <th>{t('Closed')}</th>
                <th className="num">{t('Exit price')}</th>
                <th>{t('Closed by')}</th>
                <th className="num">{t('Return')}</th>
              </tr>
            </thead>
            <tbody>
              {trades.map((trade) => (
                <tr key={trade.entry_time + trade.side}>
                  <td>{label(trade.side)}</td>
                  <td className="secondary tnum">{when(trade.entry_time)}</td>
                  <td className="num">{money(trade.entry_price)}</td>
                  <td className="secondary tnum">{when(trade.exit_time)}</td>
                  <td className="num">{money(trade.exit_price)}</td>
                  <td className="secondary">
                    {trade.exit_reason === 'signal' && trade.side === 'short'
                      ? t('Buy signal')
                      : EXITS[trade.exit_reason]}
                  </td>
                  <td className={`num ${tone(trade.return)}`}>
                    {ratioPercent(trade.return, { signed: true })}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

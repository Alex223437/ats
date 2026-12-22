import { useState } from 'react';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import Segmented from '@/components/ui/Segmented';
import CircleIcon from '@/assets/svg/circle.svg?react';
import { date, dateTime, label, money, number, ratioPercent, tone } from '@/utils/format';

const EXITS = {
  signal: 'Sell signal',
  stop_loss: 'Stop loss',
  take_profit: 'Take profit',
  end_of_data: 'End of the period',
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
  const shown = trades.length < total ? `, the last ${trades.length} shown` : '';
  return (
    <Card title="Trades" subtitle={total ? `${number(total, 0)} round trips${shown}` : undefined}>
      {tested.length > 1 && (
        <div className="bt-trades__choice">
          <Segmented
            size="sm"
            label="Strategy"
            options={tested.map((s) => ({ value: s.id, label: s.title }))}
            value={strategy.id}
            onChange={setChosen}
          />
        </div>
      )}
      {!trades.length ? (
        <EmptyState doodle={CircleIcon} title="No trades" compact>
          The rules never matched in this period. Try a longer period or other rules.
        </EmptyState>
      ) : (
        <div className="table-scroll bt-trades">
          <table className="table">
            <thead>
              <tr>
                <th>Position</th>
                <th>Opened</th>
                <th className="num">Entry price</th>
                <th>Closed</th>
                <th className="num">Exit price</th>
                <th>Closed by</th>
                <th className="num">Return</th>
              </tr>
            </thead>
            <tbody>
              {trades.map((t) => (
                <tr key={t.entry_time + t.side}>
                  <td>{label(t.side)}</td>
                  <td className="secondary tnum">{when(t.entry_time)}</td>
                  <td className="num">{money(t.entry_price)}</td>
                  <td className="secondary tnum">{when(t.exit_time)}</td>
                  <td className="num">{money(t.exit_price)}</td>
                  <td className="secondary">
                    {t.exit_reason === 'signal' && t.side === 'short'
                      ? 'Buy signal'
                      : EXITS[t.exit_reason]}
                  </td>
                  <td className={`num ${tone(t.return)}`}>
                    {ratioPercent(t.return, { signed: true })}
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

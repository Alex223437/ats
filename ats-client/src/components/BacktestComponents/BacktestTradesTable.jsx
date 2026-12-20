import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import SignalMark from '@/components/ui/SignalMark';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import CircleIcon from '@/assets/svg/circle.svg?react';
import { dateTime, label, money, percent, tone } from '@/utils/format';

export default function BacktestTradesTable({ trades = [], loading = false }) {
  const hasData = Array.isArray(trades) && trades.length > 0;
  return (
    <Card title="Trades" subtitle={hasData ? `${trades.length} trades in the period` : undefined}>
      {loading ? (
        <SkeletonBlock rows={5} />
      ) : !hasData ? (
        <EmptyState doodle={CircleIcon} title="No trades" compact>
          The rules never matched in this period. Try a longer period or other rules.
        </EmptyState>
      ) : (
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th className="num">#</th>
                <th>Time</th>
                <th>Side</th>
                <th className="num">Price</th>
                <th>Result</th>
                <th className="num">Return</th>
              </tr>
            </thead>
            <tbody>
              {trades.map((trade, index) => (
                <tr key={index}>
                  <td className="num muted">{index + 1}</td>
                  <td className="muted tnum">{dateTime(trade.time)}</td>
                  <td>
                    <SignalMark action={trade.action} />
                  </td>
                  <td className="num">{money(trade.price)}</td>
                  <td className="secondary">{label(trade.result)}</td>
                  <td className={`num ${tone(trade.pnl)}`}>{percent(trade.pnl, { signed: true })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

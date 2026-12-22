import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import SignalMark from '@/components/ui/SignalMark';
import StatusDot from '@/components/ui/StatusDot';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import CircleIcon from '@/assets/svg/circle.svg?react';
import { dateTime, label, money, number } from '@/utils/format';

const statusTone = (status) =>
  status === 'filled' || status === 'executed'
    ? 'positive'
    : status === 'rejected' || status === 'failed'
      ? 'negative'
      : 'neutral';

export default function TradesTable({ trades = [], loading = false, filtered = false }) {
  const hasData = Array.isArray(trades) && trades.length > 0;
  return (
    <Card title={hasData ? `Trades (${trades.length})` : 'Trades'}>
      {loading ? (
        <SkeletonBlock rows={5} />
      ) : !hasData ? (
        <EmptyState
          doodle={CircleIcon}
          title={filtered ? 'No trades match the filters' : 'No trades yet'}
          compact
        >
          {filtered
            ? 'Try a longer period, or another strategy or ticker.'
            : 'Trades of your strategies and your own orders show up here once they happen.'}
        </EmptyState>
      ) : (
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Ticker</th>
                <th>Side</th>
                <th className="num">Price</th>
                <th className="num">Shares</th>
                <th>Status</th>
                <th>Strategy</th>
              </tr>
            </thead>
            <tbody>
              {trades.map((trade, index) => (
                <tr key={trade.id ?? index}>
                  <td className="secondary tnum">{dateTime(trade.timestamp)}</td>
                  <td className="ticker">{trade.symbol}</td>
                  <td>
                    <SignalMark action={trade.action} />
                  </td>
                  <td className="num">{money(trade.price)}</td>
                  <td className="num">{number(trade.quantity, 0)}</td>
                  <td>
                    <StatusDot tone={statusTone(trade.status)}>{label(trade.status)}</StatusDot>
                  </td>
                  <td className="secondary">{trade.strategy_title || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

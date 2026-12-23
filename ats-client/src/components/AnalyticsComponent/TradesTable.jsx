import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import SignalMark from '@/components/ui/SignalMark';
import StatusDot from '@/components/ui/StatusDot';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import CircleIcon from '@/assets/svg/circle.svg?react';
import { dateTime, label, money, shares, signedMoney, tone } from '@/utils/format';

const STATES = {
  filled: ['positive', 'Filled'],
  partially_filled: ['accent', 'Partly filled'],
  rejected: ['negative', 'Refused'],
  lost: ['negative', 'Not received'],
  canceled: ['neutral', 'Canceled'],
  expired: ['neutral', 'Expired'],
  replaced: ['neutral', 'Changed at Alpaca'],
};

/** The orders of the strategies, what came of them and what the closing ones earned. */
export default function TradesTable({ orders = [], loading = false, filtered = false }) {
  const hasData = orders.length > 0;
  return (
    <Card title={hasData ? `Orders (${orders.length})` : 'Orders'}>
      {loading ? (
        <SkeletonBlock rows={5} />
      ) : !hasData ? (
        <EmptyState
          doodle={CircleIcon}
          title={filtered ? 'No orders match the filters' : 'No orders yet'}
          compact
        >
          {filtered
            ? 'Try a longer period, or another strategy or ticker.'
            : 'Orders of the strategies that trade for you show up here. The ones you place by hand are on the Trading page.'}
        </EmptyState>
      ) : (
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Ticker</th>
                <th>Side</th>
                <th>Because of</th>
                <th className="num">Shares</th>
                <th className="num">Price</th>
                <th className="num">Profit</th>
                <th>Status</th>
                <th>Strategy</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((order) => {
                const [statusTone, status] = STATES[order.status] || ['accent', 'Waiting'];
                return (
                  <tr key={order.id}>
                    <td className="secondary tnum">{dateTime(order.time)}</td>
                    <td className="ticker">{order.symbol}</td>
                    <td>
                      <SignalMark action={order.action} />
                    </td>
                    <td className="secondary">{label(order.reason)}</td>
                    <td className="num">{shares(order.quantity)}</td>
                    <td className="num">{money(order.price)}</td>
                    <td className={`num ${tone(order.pnl)}`}>{signedMoney(order.pnl)}</td>
                    <td>
                      <StatusDot tone={statusTone}>{status}</StatusDot>
                    </td>
                    <td className="secondary">{order.strategy}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

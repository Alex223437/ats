import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import SignalMark from '@/components/ui/SignalMark';
import StatusDot from '@/components/ui/StatusDot';
import SkeletonBlock from '../LoadingComponents/SkeletonBlock/SkeletonBlock';
import SunIcon from '@/assets/svg/sun.svg?react';
import { dateTime, label, money, number } from '@/utils/format';

// Alpaca order states that can still be canceled.
const OPEN = new Set([
  'new',
  'accepted',
  'pending_new',
  'partially_filled',
  'held',
  'accepted_for_bidding',
  'pending_replace',
  'calculated',
]);

const statusTone = (status) => {
  if (status === 'filled') return 'positive';
  if (status === 'rejected') return 'negative';
  if (OPEN.has(status)) return 'accent';
  return 'neutral';
};

const OrdersTable = ({ orders, loading, onCancel }) => (
  <Card title="Orders" subtitle="Your latest orders at Alpaca, open ones can be canceled">
    {loading ? (
      <SkeletonBlock rows={4} />
    ) : orders && orders.length > 0 ? (
      <div className="table-scroll">
        <table className="table">
          <thead>
            <tr>
              <th>Sent</th>
              <th>Ticker</th>
              <th>Side</th>
              <th>Type</th>
              <th className="num">Shares</th>
              <th className="num">Filled</th>
              <th className="num">Avg price</th>
              <th>Status</th>
              <th className="actions">
                <span className="visually-hidden">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {orders.map((order) => (
              <tr key={order.id || `${order.symbol}-${order.submitted_at}`}>
                <td className="secondary tnum">{dateTime(order.submitted_at)}</td>
                <td className="ticker">{order.symbol}</td>
                <td>
                  <SignalMark action={order.side} />
                </td>
                <td className="secondary">{label(order.type || order.order_type)}</td>
                <td className="num">{number(order.qty, 0)}</td>
                <td className="num">{number(order.filled_qty, 0)}</td>
                <td className="num">{money(order.avg_fill_price)}</td>
                <td>
                  <StatusDot tone={statusTone(order.status)}>{label(order.status)}</StatusDot>
                </td>
                <td className="actions">
                  {OPEN.has(order.status) && (
                    <button
                      type="button"
                      className="btn btn--ghost btn--sm"
                      onClick={() => onCancel(order.id)}
                    >
                      Cancel
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    ) : (
      <EmptyState doodle={SunIcon} title="No orders yet" compact>
        Orders you place with the form, or that your strategies place, show up here.
      </EmptyState>
    )}
  </Card>
);

export default OrdersTable;

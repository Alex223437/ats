import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import SignalMark from '@/components/ui/SignalMark';
import StatusDot from '@/components/ui/StatusDot';
import SunIcon from '@/assets/svg/sun.svg?react';
import { dateTime, label, money, shares } from '@/utils/format';
import { t } from '@/i18n';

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

const OrdersTable = ({ orders, onCancel }) => (
  <Card title={t('Orders')} subtitle={t('Your latest orders at Alpaca, open ones can be canceled')}>
    {orders.length > 0 ? (
      <div className="table-scroll">
        <table className="table">
          <thead>
            <tr>
              <th>{t('Sent|time')}</th>
              <th>{t('Ticker')}</th>
              <th>{t('Side')}</th>
              <th>{t('Type')}</th>
              <th className="num">{t('Amount')}</th>
              <th className="num">{t('Filled')}</th>
              <th className="num">{t('Avg price')}</th>
              <th>{t('Status')}</th>
              <th className="actions">
                <span className="visually-hidden">{t('Actions')}</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {orders.map((order) => (
              <tr key={order.id}>
                <td className="secondary tnum">{dateTime(order.submitted_at)}</td>
                <td className="ticker">{order.symbol}</td>
                <td>
                  <SignalMark action={order.side} />
                </td>
                <td className="secondary">{label(order.type)}</td>
                <td className="num">
                  {order.qty === null ? money(order.notional) : shares(order.qty)}
                </td>
                <td className="num">{shares(order.filled_qty)}</td>
                <td className="num">{money(order.filled_avg_price)}</td>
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
                      {t('Cancel')}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    ) : (
      <EmptyState doodle={SunIcon} title={t('No orders yet')} compact>
        {t('Orders you place with the form, or that your strategies place, show up here.')}
      </EmptyState>
    )}
  </Card>
);

export default OrdersTable;

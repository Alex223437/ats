import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import SignalMark from '@/components/ui/SignalMark';
import StatusDot from '@/components/ui/StatusDot';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import CircleIcon from '@/assets/svg/circle.svg?react';
import { dateTime, label, money, shares, signedMoney, tone } from '@/utils/format';
import { t } from '@/i18n';

const STATES = {
  filled: ['positive', t('Filled')],
  partially_filled: ['accent', t('Partly filled')],
  rejected: ['negative', t('Refused')],
  lost: ['negative', t('Not received')],
  canceled: ['neutral', t('Canceled')],
  expired: ['neutral', t('Expired')],
  replaced: ['neutral', t('Changed at Alpaca')],
};

/** The orders of the strategies, what came of them and what the closing ones earned. */
export default function TradesTable({ orders = [], loading = false, filtered = false }) {
  const hasData = orders.length > 0;
  return (
    <Card title={hasData ? t('Orders ({count})', { count: orders.length }) : t('Orders')}>
      {loading ? (
        <SkeletonBlock rows={5} />
      ) : !hasData ? (
        <EmptyState
          doodle={CircleIcon}
          title={filtered ? t('No orders match the filters') : t('No orders yet')}
          compact
        >
          {filtered
            ? t('Try a longer period, or another strategy or ticker.')
            : t(
                'Orders of the strategies that trade for you show up here. The ones you place by hand are on the Trading page.'
              )}
        </EmptyState>
      ) : (
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>{t('Time')}</th>
                <th>{t('Ticker')}</th>
                <th>{t('Side')}</th>
                <th>{t('Because of')}</th>
                <th className="num">{t('Shares|quantity')}</th>
                <th className="num">{t('Price')}</th>
                <th className="num">{t('Profit')}</th>
                <th>{t('Status')}</th>
                <th>{t('Strategy')}</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((order) => {
                const [statusTone, status] = STATES[order.status] || ['accent', t('Waiting')];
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

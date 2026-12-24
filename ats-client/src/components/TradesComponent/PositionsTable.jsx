import { useState } from 'react';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import ConfirmModal from '@/components/ModalComponent/ConfirmModal';
import FlowerIcon from '@/assets/svg/flower.svg?react';
import { money, ratioPercent, shares, signedMoney, tone } from '@/utils/format';
import { t } from '@/i18n';

const PositionsTable = ({ positions, onClose }) => {
  const [closing, setClosing] = useState(null);

  return (
    <Card title={t('Positions')} subtitle={t('What you hold now, valued at the last price')}>
      {positions.length > 0 ? (
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>{t('Ticker')}</th>
                <th className="num">{t('Shares|quantity')}</th>
                <th className="num">{t('Avg cost')}</th>
                <th className="num">{t('Price')}</th>
                <th className="num">{t('Value')}</th>
                <th className="num">{t('Profit')}</th>
                <th className="num">{t('Return')}</th>
                <th className="actions">
                  <span className="visually-hidden">{t('Actions')}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {positions.map((pos) => (
                <tr key={pos.symbol}>
                  <td className="ticker">{pos.symbol}</td>
                  <td className="num">{shares(pos.qty)}</td>
                  <td className="num">{money(pos.avg_entry_price)}</td>
                  <td className="num">{money(pos.current_price)}</td>
                  <td className="num">{money(pos.market_value)}</td>
                  <td className={`num ${tone(pos.unrealized_pl)}`}>
                    {signedMoney(pos.unrealized_pl)}
                  </td>
                  <td className={`num ${tone(pos.unrealized_plpc)}`}>
                    {ratioPercent(pos.unrealized_plpc, { signed: true })}
                  </td>
                  <td className="actions">
                    <button
                      type="button"
                      className="btn btn--ghost btn--sm"
                      onClick={() => setClosing(pos)}
                    >
                      {t('Close|position')}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState doodle={FlowerIcon} title={t('You hold nothing yet')} compact>
          {t('After a buy order fills, the position shows here with its profit or loss.')}
        </EmptyState>
      )}

      <ConfirmModal
        isOpen={Boolean(closing)}
        title={t('Close the {symbol} position?', { symbol: closing?.symbol })}
        message={
          closing?.qty < 0
            ? t('The borrowed shares are bought back at market. This cannot be undone.')
            : t('All shares are sold at market. This cannot be undone.')
        }
        confirmText={closing?.qty < 0 ? t('Buy back all') : t('Sell all')}
        onConfirm={async () => {
          const { symbol } = closing;
          setClosing(null);
          await onClose(symbol);
        }}
        onCancel={() => setClosing(null)}
      />
    </Card>
  );
};

export default PositionsTable;

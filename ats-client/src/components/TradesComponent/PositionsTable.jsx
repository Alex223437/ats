import { useState } from 'react';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import ConfirmModal from '@/components/ModalComponent/ConfirmModal';
import SkeletonBlock from '../LoadingComponents/SkeletonBlock/SkeletonBlock';
import FlowerIcon from '@/assets/svg/flower.svg?react';
import { money, number, ratioPercent, signedMoney, tone } from '@/utils/format';

const PositionsTable = ({ positions, loading, onClose }) => {
  const [closing, setClosing] = useState(null);

  return (
    <Card title="Positions" subtitle="What you hold now, valued at the last price">
      {loading ? (
        <SkeletonBlock rows={4} />
      ) : positions && positions.length > 0 ? (
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>Ticker</th>
                <th className="num">Shares</th>
                <th className="num">Avg cost</th>
                <th className="num">Price</th>
                <th className="num">Value</th>
                <th className="num">Profit</th>
                <th className="num">Return</th>
                <th className="actions">
                  <span className="visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {positions.map((pos) => (
                <tr key={`${pos.symbol}-${pos.qty}-${pos.avg_entry_price}`}>
                  <td className="ticker">{pos.symbol}</td>
                  <td className="num">{number(pos.qty, 0)}</td>
                  <td className="num">{money(pos.avg_entry_price)}</td>
                  <td className="num">{money(pos.current_price)}</td>
                  <td className="num">{money(Number(pos.qty) * Number(pos.current_price))}</td>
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
                      onClick={() => setClosing(pos.symbol)}
                    >
                      Close
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState doodle={FlowerIcon} title="You hold nothing yet" compact>
          After a buy order fills, the position shows here with its profit or loss.
        </EmptyState>
      )}

      <ConfirmModal
        isOpen={Boolean(closing)}
        title={`Close the ${closing} position?`}
        message="All shares are sold at market. This cannot be undone."
        confirmText="Sell all"
        onConfirm={async () => {
          const symbol = closing;
          setClosing(null);
          await onClose(symbol);
        }}
        onCancel={() => setClosing(null)}
      />
    </Card>
  );
};

export default PositionsTable;

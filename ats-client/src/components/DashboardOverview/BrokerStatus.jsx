import { useState } from 'react';
import { Link } from 'react-router-dom';
import toast from 'react-hot-toast';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import StatusDot from '@/components/ui/StatusDot';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import ConfirmModal from '@/components/ModalComponent/ConfirmModal';
import CrossIcon from '@/assets/svg/cross.svg?react';
import useBrokerApi from '@/hooks/useBrokerApi';
import { reasonOf } from '@/utils/errors';
import { money, signedMoney, tone, label } from '@/utils/format';

const TITLE = 'Broker account';

const BrokerStatus = ({ broker, loading, setBrokerInfo }) => {
  const { disconnectBroker } = useBrokerApi();
  const [disconnecting, setDisconnecting] = useState(false);
  const [showModal, setShowModal] = useState(false);

  const handleDisconnect = async () => {
    setDisconnecting(true);
    try {
      await disconnectBroker();
      setBrokerInfo(null);
      toast.success('Alpaca disconnected');
    } catch (err) {
      toast.error(reasonOf(err, 'Alpaca is still connected, try again'));
    } finally {
      setDisconnecting(false);
      setShowModal(false);
    }
  };

  if (loading) {
    return (
      <Card title={TITLE}>
        <SkeletonBlock rows={6} />
      </Card>
    );
  }

  // The account is connected but Alpaca refuses it, for example after its keys were renewed.
  if (broker && !broker.connected) {
    return (
      <Card title={TITLE}>
        <EmptyState
          doodle={CrossIcon}
          title="Alpaca needs your attention"
          compact
          action={
            <Link to="/settings" className="btn btn--secondary btn--sm">
              Open settings
            </Link>
          }
        >
          {broker.error}
        </EmptyState>
      </Card>
    );
  }

  if (!broker) {
    return (
      <Card title={TITLE}>
        <EmptyState
          doodle={CrossIcon}
          title="No broker connected"
          compact
          action={
            <Link to="/settings" className="btn btn--secondary btn--sm">
              Connect Alpaca
            </Link>
          }
        >
          Connect your Alpaca paper account to trade and to see your balance here.
        </EmptyState>
      </Card>
    );
  }

  const active = broker.account_status === 'ACTIVE';
  const rows = [
    ['Cash', money(broker.cash)],
    ['Buying power', money(broker.buying_power)],
    ["Today's profit", signedMoney(broker.today_pnl), tone(broker.today_pnl)],
    ['Total profit', signedMoney(broker.total_pnl), tone(broker.total_pnl)],
  ];

  return (
    <>
      <Card
        className="broker"
        title={TITLE}
        actions={
          <button
            type="button"
            className="btn btn--ghost btn--sm"
            onClick={() => setShowModal(true)}
            disabled={disconnecting}
          >
            Disconnect
          </button>
        }
      >
        <StatusDot tone={active ? 'positive' : 'accent'}>
          {!active
            ? `Alpaca: ${label(broker.account_status)}`
            : broker.paper
              ? 'Paper account, virtual money'
              : 'Live account, real money'}
        </StatusDot>
        <p className="broker__label">Portfolio value</p>
        <p className="broker__value num">{money(broker.portfolio_value)}</p>
        <dl className="broker__rows">
          {rows.map(([name, value, valueTone]) => (
            <div key={name} className="broker__row">
              <dt>{name}</dt>
              <dd className={`num ${valueTone || ''}`}>{value}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <ConfirmModal
        isOpen={showModal}
        title="Disconnect Alpaca?"
        message="Strategies stop placing orders until you connect the account again. Your positions at Alpaca stay as they are."
        confirmText="Disconnect"
        busyText="Disconnecting…"
        onConfirm={handleDisconnect}
        onCancel={() => setShowModal(false)}
        loading={disconnecting}
      />
    </>
  );
};

export default BrokerStatus;

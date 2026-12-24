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
import { fromServer, t } from '@/i18n';

const TITLE = t('Broker account');

const BrokerStatus = ({ broker, loading, setBrokerInfo }) => {
  const { disconnectBroker } = useBrokerApi();
  const [disconnecting, setDisconnecting] = useState(false);
  const [showModal, setShowModal] = useState(false);

  const handleDisconnect = async () => {
    setDisconnecting(true);
    try {
      await disconnectBroker();
      setBrokerInfo(null);
      toast.success(t('Alpaca disconnected'));
    } catch (err) {
      toast.error(reasonOf(err, t('Alpaca is still connected, try again')));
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
          title={t('Alpaca needs your attention')}
          compact
          action={
            <Link to="/settings" className="btn btn--secondary btn--sm">
              {t('Open settings')}
            </Link>
          }
        >
          {fromServer(broker.error)}
        </EmptyState>
      </Card>
    );
  }

  if (!broker) {
    return (
      <Card title={TITLE}>
        <EmptyState
          doodle={CrossIcon}
          title={t('No broker connected')}
          compact
          action={
            <Link to="/settings" className="btn btn--secondary btn--sm">
              {t('Connect Alpaca')}
            </Link>
          }
        >
          {t('Connect your Alpaca paper account to trade and to see your balance here.')}
        </EmptyState>
      </Card>
    );
  }

  const active = broker.account_status === 'ACTIVE';
  const rows = [
    [t('Cash'), money(broker.cash)],
    [t('Buying power'), money(broker.buying_power)],
    [t("Today's profit"), signedMoney(broker.today_pnl), tone(broker.today_pnl)],
    [t('Total profit'), signedMoney(broker.total_pnl), tone(broker.total_pnl)],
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
            {t('Disconnect')}
          </button>
        }
      >
        <StatusDot tone={active ? 'positive' : 'accent'}>
          {!active
            ? `Alpaca: ${label(broker.account_status)}`
            : broker.paper
              ? t('Paper account, virtual money')
              : t('Live account, real money')}
        </StatusDot>
        <p className="broker__label">{t('Portfolio value')}</p>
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
        title={t('Disconnect Alpaca?')}
        message={t(
          'Strategies stop placing orders until you connect the account again. Your positions at Alpaca stay as they are.'
        )}
        confirmText={t('Disconnect')}
        busyText={t('Disconnecting…')}
        onConfirm={handleDisconnect}
        onCancel={() => setShowModal(false)}
        loading={disconnecting}
      />
    </>
  );
};

export default BrokerStatus;

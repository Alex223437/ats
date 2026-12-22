import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import useSettingsApi from '@/hooks/useSettingsApi';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import StatusDot from '@/components/ui/StatusDot';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import ConfirmModal from '../ModalComponent/ConfirmModal';

const PAPER_URL = 'https://paper-api.alpaca.markets';

const BrokerIntegrationCard = () => {
  const {
    fetchBroker,
    updateBroker,
    disconnectBroker,
    loadingBroker,
    updatingBroker,
    disconnectingBroker,
  } = useSettingsApi();

  const [apiKey, setApiKey] = useState('');
  const [apiSecret, setApiSecret] = useState('');
  const [baseUrl, setBaseUrl] = useState(PAPER_URL);
  const [connected, setConnected] = useState(false);
  const [showModal, setShowModal] = useState(false);

  useEffect(() => {
    fetchBroker()
      .then((res) => {
        setConnected(Boolean(res?.connected));
        if (res?.connected) setBaseUrl(res.base_url || PAPER_URL);
      })
      .catch(() => setConnected(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleConnect = async (e) => {
    e.preventDefault();
    if (!apiKey.trim() || !apiSecret.trim()) return toast.error('Enter the key ID and the secret');
    try {
      await updateBroker({
        broker: 'alpaca',
        api_key: apiKey.trim(),
        api_secret: apiSecret.trim(),
        base_url: baseUrl,
      });
      toast.success('Alpaca connected');
      setConnected(true);
      setApiKey('');
      setApiSecret('');
    } catch {
      toast.error('Alpaca did not accept the keys, check them and the address');
    }
  };

  const confirmDisconnect = async () => {
    try {
      await disconnectBroker('alpaca');
      toast.success('Alpaca disconnected');
      setConnected(false);
    } catch {
      toast.error('Could not disconnect Alpaca');
    } finally {
      setShowModal(false);
    }
  };

  const paper = baseUrl.includes('paper');

  return (
    <Card
      as={connected ? 'section' : 'form'}
      onSubmit={connected ? undefined : handleConnect}
      title="Alpaca"
      actions={
        !loadingBroker && (
          <StatusDot tone={connected ? 'positive' : 'neutral'}>
            {connected ? 'Connected' : 'Not connected'}
          </StatusDot>
        )
      }
    >
      {loadingBroker ? (
        <SkeletonBlock rows={3} />
      ) : connected ? (
        <>
          <p className="secondary">
            {paper
              ? 'This is a paper account: trades use virtual money.'
              : 'This is a live account: trades use real money.'}
          </p>
          <div className="settings-actions">
            <button
              type="button"
              className="btn btn--danger"
              onClick={() => setShowModal(true)}
              disabled={disconnectingBroker}
            >
              {disconnectingBroker ? 'Disconnecting…' : 'Disconnect'}
            </button>
          </div>
        </>
      ) : (
        <>
          <ol className="settings-steps">
            <li>Sign in at alpaca.markets and open your paper trading account.</li>
            <li>
              Under API keys, generate a key. Copy the key ID and the secret: the secret is shown
              only once.
            </li>
            <li>Paste both here and connect.</li>
          </ol>
          <div className="form-grid form-grid--3">
            <Field label="Key ID" htmlFor="alpaca-key">
              <input
                id="alpaca-key"
                type="text"
                autoComplete="off"
                spellCheck={false}
                placeholder="PK…"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                disabled={updatingBroker}
              />
            </Field>
            <Field label="Secret" htmlFor="alpaca-secret">
              <input
                id="alpaca-secret"
                type="password"
                autoComplete="off"
                value={apiSecret}
                onChange={(e) => setApiSecret(e.target.value)}
                disabled={updatingBroker}
              />
            </Field>
            <Field
              label="Address"
              htmlFor="alpaca-url"
              hint="Paper trading uses paper-api.alpaca.markets. Change it only for a live account, which trades real money."
            >
              <input
                id="alpaca-url"
                type="url"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                disabled={updatingBroker}
              />
            </Field>
          </div>
          <div className="settings-actions">
            <button type="submit" className="btn btn--primary" disabled={updatingBroker}>
              {updatingBroker ? 'Connecting…' : 'Connect Alpaca'}
            </button>
          </div>
        </>
      )}

      <ConfirmModal
        isOpen={showModal}
        title="Disconnect Alpaca?"
        message="Strategies stop placing orders until you connect again. Positions at Alpaca stay as they are."
        confirmText="Disconnect"
        busyText="Disconnecting…"
        loading={disconnectingBroker}
        onConfirm={confirmDisconnect}
        onCancel={() => setShowModal(false)}
      />
    </Card>
  );
};

export default BrokerIntegrationCard;

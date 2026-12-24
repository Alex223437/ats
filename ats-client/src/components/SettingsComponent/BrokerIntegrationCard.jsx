import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import useBrokerApi from '@/hooks/useBrokerApi';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Segmented from '@/components/ui/Segmented';
import StatusDot from '@/components/ui/StatusDot';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import { reasonOf } from '@/utils/errors';
import ConfirmModal from '../ModalComponent/ConfirmModal';
import { fromServer, t } from '@/i18n';

const ACCOUNTS = {
  paper: { label: t('Paper'), url: 'https://paper-api.alpaca.markets' },
  live: { label: t('Live'), url: 'https://api.alpaca.markets' },
};

const BrokerIntegrationCard = () => {
  const { checkBroker, connectBroker, disconnectBroker } = useBrokerApi();

  // undefined until checked, null without an account.
  const [broker, setBroker] = useState(undefined);
  const [replacing, setReplacing] = useState(false);
  const [apiKey, setApiKey] = useState('');
  const [apiSecret, setApiSecret] = useState('');
  const [account, setAccount] = useState('paper');
  const [busy, setBusy] = useState(false);
  const [showModal, setShowModal] = useState(false);

  const load = useCallback(async () => {
    try {
      setBroker(await checkBroker());
    } catch {
      setBroker({ connected: false, error: t('Could not check the connection, try again later.') });
    }
  }, [checkBroker]);

  useEffect(() => {
    load();
  }, [load]);

  const handleConnect = async (e) => {
    e.preventDefault();
    if (!apiKey.trim() || !apiSecret.trim())
      return toast.error(t('Enter the key ID and the secret'));
    setBusy(true);
    try {
      await connectBroker({
        api_key: apiKey.trim(),
        api_secret: apiSecret.trim(),
        base_url: ACCOUNTS[account].url,
      });
      toast.success(t('Alpaca connected'));
      setApiKey('');
      setApiSecret('');
      setReplacing(false);
      await load();
    } catch (err) {
      toast.error(reasonOf(err, t('Alpaca was not connected, try again')));
    } finally {
      setBusy(false);
    }
  };

  const confirmDisconnect = async () => {
    setBusy(true);
    try {
      await disconnectBroker();
      toast.success(t('Alpaca disconnected'));
      setBroker(null);
      setReplacing(false);
    } catch (err) {
      toast.error(reasonOf(err, t('Alpaca is still connected, try again')));
    } finally {
      setBusy(false);
      setShowModal(false);
    }
  };

  const loading = broker === undefined;
  const connected = Boolean(broker?.connected);
  const showForm = !loading && (!connected || replacing);
  const status = connected ? t('Connected') : broker ? t('Not working') : t('Not connected');
  const tone = connected ? 'positive' : broker ? 'negative' : 'neutral';

  const disconnect = (
    <button
      type="button"
      className="btn btn--danger"
      onClick={() => setShowModal(true)}
      disabled={busy}
    >
      {t('Disconnect')}
    </button>
  );

  return (
    <Card
      as={showForm ? 'form' : 'section'}
      onSubmit={showForm ? handleConnect : undefined}
      title="Alpaca"
      actions={!loading && <StatusDot tone={tone}>{status}</StatusDot>}
    >
      {loading && <SkeletonBlock rows={3} />}

      {broker && (
        <p className="secondary">
          {!connected
            ? t('{error} Strategies cannot trade until you connect working keys.', {
                error: fromServer(broker.error),
              })
            : broker.paper
              ? t('This is a paper account: trades use virtual money.')
              : t('This is a live account: trades use real money.')}
        </p>
      )}

      {connected && !replacing && (
        <div className="settings-actions">
          <button type="button" className="btn btn--secondary" onClick={() => setReplacing(true)}>
            {t('Replace the keys')}
          </button>
          {disconnect}
        </div>
      )}

      {showForm && (
        <>
          <ol className="settings-steps">
            <li>{t('Sign in at alpaca.markets and open your paper trading account.')}</li>
            <li>
              {t(
                'Under API keys, generate a key. Copy the key ID and the secret: the secret is shown only once.'
              )}
            </li>
            <li>{t('Paste both here and connect. ATS stores them encrypted.')}</li>
          </ol>
          <div className="form-grid form-grid--3">
            <Field label={t('Key ID')} htmlFor="alpaca-key">
              <input
                id="alpaca-key"
                type="text"
                autoComplete="off"
                spellCheck={false}
                placeholder={account === 'paper' ? 'PK…' : 'AK…'}
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                disabled={busy}
              />
            </Field>
            <Field label={t('Secret')} htmlFor="alpaca-secret">
              <input
                id="alpaca-secret"
                type="password"
                autoComplete="off"
                value={apiSecret}
                onChange={(e) => setApiSecret(e.target.value)}
                disabled={busy}
              />
            </Field>
            <Field
              label={t('Account')}
              help={
                account === 'paper'
                  ? t('Virtual money, nothing real is at risk.')
                  : t('Real money: your strategies trade with it.')
              }
            >
              <Segmented
                block
                label={t('Account')}
                value={account}
                onChange={setAccount}
                disabled={busy}
                options={Object.entries(ACCOUNTS).map(([value, { label }]) => ({ value, label }))}
              />
            </Field>
          </div>
          <div className="settings-actions">
            {broker && !connected && disconnect}
            {replacing && (
              <button
                type="button"
                className="btn btn--ghost"
                onClick={() => setReplacing(false)}
                disabled={busy}
              >
                {t('Keep the old ones')}
              </button>
            )}
            <button type="submit" className="btn btn--primary" disabled={busy}>
              {busy ? t('Connecting…') : t('Connect Alpaca')}
            </button>
          </div>
        </>
      )}

      <ConfirmModal
        isOpen={showModal}
        title={t('Disconnect Alpaca?')}
        message={t(
          'Strategies stop placing orders until you connect again. Positions at Alpaca stay as they are.'
        )}
        confirmText={t('Disconnect')}
        busyText={t('Disconnecting…')}
        loading={busy}
        onConfirm={confirmDisconnect}
        onCancel={() => setShowModal(false)}
      />
    </Card>
  );
};

export default BrokerIntegrationCard;

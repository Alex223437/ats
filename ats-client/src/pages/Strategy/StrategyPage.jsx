import { useEffect, useState } from 'react';
import { toast } from 'react-hot-toast';
import StrategyForm from '../../components/StrategyComponent/StrategyForm';
import StrategySidebar from '../../components/AsideComponent/AsideStrategy';
import StrategyDetails from '../../components/StrategyComponent/StrategyDetails';
import PageHeader from '@/components/ui/PageHeader';
import Segmented from '@/components/ui/Segmented';
import StrategyLogModal from '../../components/StrategyComponent/StrategyLogModal';
import TensorFlowStrategyForm from '../../components/StrategyComponent/TensorFlowForm';
import useStrategyApi from '@/hooks/useStrategyApi';
import { reasonOf } from '@/utils/errors';
import { t } from '@/i18n';

import './StrategyPage.scss';

const StrategyPage = () => {
  const { strategies, loading, refresh, ...api } = useStrategyApi();
  const [selectedId, setSelectedId] = useState(null);
  const [newType, setNewType] = useState('custom');
  const [log, setLog] = useState(null);

  const selected = strategies.find((s) => s.id === selectedId) || null;

  useEffect(() => {
    refresh().catch(() => toast.error(t('Could not load your strategies, open the page again')));
  }, [refresh]);

  /** Does something with a strategy, says how it went and shows the new state. */
  const act = async (work, done, failed) => {
    try {
      await work();
      if (done) toast.success(done);
    } catch (err) {
      toast.error(reasonOf(err, failed));
    }
    await refresh().catch(() => {});
  };

  const handleSave = async (settings, tickers) => {
    const saved = await api.save(selectedId, settings, tickers);
    await refresh();
    setSelectedId(saved.id);
  };

  const handleDelete = (id) =>
    act(
      async () => {
        await api.remove(id);
        setSelectedId(null);
      },
      t('Strategy deleted'),
      t('Could not delete the strategy')
    );

  const handleStart = (id) =>
    act(
      () => api.start(id),
      t('Started, the first check is within a minute'),
      t('It did not start')
    );

  const handleStop = (id) =>
    act(() => api.stop(id), t('Strategy stopped'), t('It did not stop, try again'));

  const handleTrain = () =>
    act(() => api.train(selectedId), t('Network trained'), t('The training failed, try again'));

  const handleDeleteNetwork = () =>
    act(
      () => api.deleteNetwork(selectedId),
      t('Network deleted'),
      t('Could not delete the network')
    );

  const handleViewLogs = async (id) => {
    try {
      const entries = await api.fetchLogs(id);
      if (entries.length === 0) toast(t('This strategy has not given any signal yet'));
      else setLog({ entries, title: strategies.find((s) => s.id === id)?.title });
    } catch {
      toast.error(t('Could not load the signals, try again'));
    }
  };

  // What a new strategy is made of; a saved one keeps its kind.
  const typeSwitch = !selected && (
    <Segmented
      size="sm"
      label={t('Kind of strategy')}
      value={newType}
      onChange={setNewType}
      options={[
        { value: 'custom', label: t('Rules') },
        { value: 'ml_tf', label: t('Neural network') },
      ]}
    />
  );
  const type = selected?.strategy_type || newType;
  const editor = {
    strategy: selected,
    onSave: handleSave,
    onDelete: handleDelete,
    typeSwitch,
  };

  return (
    <div className="page">
      <PageHeader
        title={t('Strategies')}
        description={t(
          'A strategy watches your tickers and acts when its rules are met. Build it here, test it on past prices, then start it.'
        )}
      />
      <div className="strategies">
        <StrategySidebar
          strategies={strategies}
          onSelect={(strategy) => setSelectedId(strategy.id)}
          onCreate={() => setSelectedId(null)}
          selectedStrategy={selected}
          loading={loading}
        />
        {type === 'ml_tf' ? (
          <TensorFlowStrategyForm
            key={selected?.id ?? 'new'}
            {...editor}
            onTrain={handleTrain}
            onDeleteModel={handleDeleteNetwork}
          />
        ) : (
          <StrategyForm {...editor} />
        )}
        <aside className="strategies__details">
          <StrategyDetails
            strategy={selected}
            onStart={handleStart}
            onStop={handleStop}
            onViewLogs={handleViewLogs}
          />
        </aside>
      </div>
      <StrategyLogModal
        isOpen={Boolean(log)}
        onClose={() => setLog(null)}
        logs={log?.entries}
        strategyTitle={log?.title}
      />
    </div>
  );
};

export default StrategyPage;

import { useEffect, useState } from 'react';
import StrategyForm from '../../components/StrategyComponent/StrategyForm';
import StrategySidebar from '../../components/AsideComponent/AsideStrategy';
import StrategyDetails from '../../components/StrategyComponent/StrategyDetails';
import PageHeader from '@/components/ui/PageHeader';
import Segmented from '@/components/ui/Segmented';
import StrategyLogModal from '../../components/StrategyComponent/StrategyLogModal';
import TensorFlowStrategyForm from '../../components/StrategyComponent/TensorFlowForm';
import useStrategyApi from '@/hooks/useStrategyApi';
import useStrategyLogs from '../../hooks/useStrategyLogs';
import { toast } from 'react-hot-toast';

import './StrategyPage.scss';

const StrategyPage = () => {
  const [selectedStrategy, setSelectedStrategy] = useState(null);
  const [newType, setNewType] = useState('custom');
  const [logsModal, setLogsModal] = useState({ open: false, logs: [], title: '' });

  const {
    fetchStrategies,
    createStrategy,
    updateStrategy,
    deleteStrategy,
    enableStrategy,
    disableStrategy,
    setStrategyTickers,
    loading,
    strategies,
    refreshStrategies,
    trainStrategyModel,
    deleteTrainedModel,
  } = useStrategyApi();

  const { fetchStrategyLogs } = useStrategyLogs();

  useEffect(() => {
    fetchStrategies();
  }, []);

  useEffect(() => {
    if (!selectedStrategy) return;
    const updated = strategies.find((s) => s.id === selectedStrategy.id);
    if (updated) setSelectedStrategy(updated);
  }, [strategies]);

  const handleSave = async (strategy, tickers) => {
    const saved = selectedStrategy
      ? await updateStrategy(selectedStrategy.id, strategy)
      : await createStrategy(strategy);
    // The tickers first: the list and the status read them with the strategy.
    await setStrategyTickers(saved.id, tickers);
    const updatedList = await refreshStrategies();
    setSelectedStrategy(updatedList.find((s) => s.id === saved.id));
  };

  const handleDelete = async (strategyId) => {
    try {
      await deleteStrategy(strategyId);
      setSelectedStrategy(null);
      await refreshStrategies();
      toast.success('Strategy deleted');
    } catch {
      toast.error('Could not delete the strategy');
    }
  };

  const handleStart = async (strategyId) => {
    await enableStrategy(strategyId);
    await refreshStrategies();
  };

  const handleStop = async (strategyId) => {
    await disableStrategy(strategyId);
    await refreshStrategies();
  };

  const handleViewLogs = async (strategyId) => {
    const logs = await fetchStrategyLogs(strategyId);
    const strategy = strategies.find((s) => s.id === strategyId);

    if (!logs || logs.length === 0) {
      toast('This strategy has not recorded any signal yet');
      return;
    }

    setLogsModal({ open: true, logs, title: strategy?.title || '' });
  };

  const handleTrainClick = async () => {
    try {
      await trainStrategyModel(selectedStrategy.id);
      await refreshStrategies();
      toast.success('Model trained');
    } catch {
      toast.error('Training failed, check the training data');
    }
  };

  const handleDeleteModel = async () => {
    try {
      await deleteTrainedModel(selectedStrategy.id);
      await refreshStrategies();
      toast.success('Model deleted');
    } catch {
      toast.error('Could not delete the model');
    }
  };

  // What a new strategy is made of; a saved one keeps its kind.
  const typeSwitch = !selectedStrategy && (
    <Segmented
      size="sm"
      label="Kind of strategy"
      value={newType}
      onChange={setNewType}
      options={[
        { value: 'custom', label: 'Rules' },
        { value: 'ml_tf', label: 'Neural network' },
      ]}
    />
  );
  const type = selectedStrategy?.strategy_type || newType;
  const editor = {
    strategy: selectedStrategy,
    onSave: handleSave,
    onDelete: handleDelete,
    typeSwitch,
  };

  return (
    <div className="page">
      <PageHeader
        title="Strategies"
        description="A strategy watches your tickers and acts when its rules are met. Build it here, test it on past prices, then start it."
      />
      <div className="strategies">
        <StrategySidebar
          strategies={strategies}
          onSelect={setSelectedStrategy}
          onCreate={() => setSelectedStrategy(null)}
          selectedStrategy={selectedStrategy}
          loading={loading.fetch}
        />
        {type === 'ml_tf' ? (
          <TensorFlowStrategyForm
            key={selectedStrategy?.id ?? 'new'}
            {...editor}
            onTrain={handleTrainClick}
            onDeleteModel={handleDeleteModel}
          />
        ) : (
          <StrategyForm {...editor} />
        )}
        <aside className="strategies__details">
          <StrategyDetails
            strategy={selectedStrategy}
            onStart={handleStart}
            onStop={handleStop}
            onViewLogs={handleViewLogs}
          />
        </aside>
      </div>
      <StrategyLogModal
        isOpen={logsModal.open}
        onClose={() => setLogsModal({ open: false, logs: [], title: '' })}
        logs={logsModal.logs}
        strategyTitle={logsModal.title}
      />
    </div>
  );
};

export default StrategyPage;

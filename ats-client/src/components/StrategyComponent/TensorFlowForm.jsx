import { useState, useEffect } from 'react';
import { toast } from 'react-hot-toast';
import { fetchUserStocks } from '../../services/stockService';
import { fetchStrategyTickers } from '../../services/strategyService';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import StatusDot from '@/components/ui/StatusDot';
import { dateTime } from '@/utils/format';
import EditorActions from './EditorActions';
import OrderSize from './OrderSize';
import { FormSection, TickerPicker } from './StrategyForm';
import { AUTOMATION_MODES, automationHelp } from './strategyText';
import './StrategyForm.scss';

/** Two years of prices up to today, what a new model learns from. */
const trainingPeriod = () => {
  const iso = (d) => d.toISOString().slice(0, 10);
  const to = new Date();
  const from = new Date(to);
  from.setFullYear(from.getFullYear() - 2);
  return { from: iso(from), to: iso(to) };
};

/** A strategy whose signals come from a neural network trained on the prices of one ticker. */
const TensorFlowStrategyForm = ({
  strategy,
  onSave,
  onDelete,
  onTrain,
  onDeleteModel,
  typeSwitch,
}) => {
  const [period] = useState(trainingPeriod);
  // The page mounts a new form for every strategy, so its values are the initial ones.
  const [title, setTitle] = useState(strategy?.title || '');
  const [availableTickers, setAvailableTickers] = useState([]);
  const [selectedTicker, setSelectedTicker] = useState(strategy?.training_ticker || '');
  const [selectedTickers, setSelectedTickers] = useState([]);
  const [fromDate, setFromDate] = useState(strategy?.training_from_date || period.from);
  const [toDate, setToDate] = useState(strategy?.training_to_date || period.to);
  const [isTraining, setIsTraining] = useState(false);
  const [saving, setSaving] = useState(false);
  const [tradeAmount, setTradeAmount] = useState(strategy?.trade_amount || 1);
  const [useNotional, setUseNotional] = useState(strategy?.use_notional ?? false);
  const [useBalancePercent, setUseBalancePercent] = useState(
    strategy?.use_balance_percent ?? false
  );
  const [automationMode, setAutomationMode] = useState(strategy?.automation_mode || 'NotifyOnly');
  const isEditable = !strategy?.is_enabled;

  const id = strategy?.id;
  useEffect(() => {
    fetchUserStocks().then((tickers) => setAvailableTickers(tickers || []));
    if (id) {
      fetchStrategyTickers(id).then((linked) =>
        setSelectedTickers(Array.isArray(linked) ? linked : [])
      );
    }
  }, [id]);

  const sizeBy = useNotional ? 'dollars' : useBalancePercent ? 'percent' : 'shares';
  const setSizeBy = (value) => {
    setUseNotional(value === 'dollars');
    setUseBalancePercent(value === 'percent');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!title.trim()) return toast.error('Give the strategy a name');
    if (!selectedTicker) return toast.error('Pick the ticker the model learns from');
    setSaving(true);
    try {
      const settings = {
        title,
        training_ticker: selectedTicker,
        training_from_date: fromDate,
        training_to_date: toDate,
        automation_mode: automationMode,
        trade_amount: tradeAmount,
        use_notional: useNotional,
        use_balance_percent: useBalancePercent,
        strategy_type: 'ml_tf',
      };
      await onSave(settings, selectedTickers);
      toast.success(`${title} saved`);
    } catch {
      toast.error('The strategy was not saved, try again');
    } finally {
      setSaving(false);
    }
  };

  const handleTrain = async () => {
    try {
      setIsTraining(true);
      await onTrain(strategy.id);
    } finally {
      setIsTraining(false);
    }
  };

  return (
    <Card
      as="form"
      className="editor"
      onSubmit={handleSubmit}
      title={strategy ? strategy.title : 'New strategy'}
      subtitle="Buys and sells on the signals of a neural network you train"
      actions={typeSwitch}
    >
      {strategy?.is_enabled && (
        <p className="editor__notice">This strategy is running. Stop it to change its settings.</p>
      )}

      <FormSection step={1} title="Name and tickers">
        <Field label="Name" htmlFor="tf-title">
          <input
            id="tf-title"
            type="text"
            value={title}
            placeholder="Network on SPY"
            onChange={(e) => setTitle(e.target.value)}
            disabled={!isEditable}
          />
        </Field>
        <Field
          label="Tickers to trade"
          help={
            availableTickers.length > 0 &&
            'The trained network gives signals for each ticker you pick here.'
          }
        >
          <TickerPicker
            tickers={availableTickers}
            selected={selectedTickers}
            onChange={setSelectedTickers}
            disabled={!isEditable}
          />
        </Field>
      </FormSection>

      <FormSection
        step={2}
        title="Training data"
        hint="The network learns from the hourly prices of one ticker in this period. Train it again after you change the data."
      >
        <div className="form-grid form-grid--3">
          <Field label="Learn from" htmlFor="tf-ticker">
            <select
              id="tf-ticker"
              value={selectedTicker}
              onChange={(e) => setSelectedTicker(e.target.value)}
              disabled={!isEditable}
            >
              <option value="">Pick a ticker</option>
              {availableTickers.map((ticker) => (
                <option key={ticker} value={ticker}>
                  {ticker}
                </option>
              ))}
            </select>
          </Field>
          <Field label="From" htmlFor="tf-from">
            <input
              id="tf-from"
              type="date"
              value={fromDate}
              onChange={(e) => setFromDate(e.target.value)}
              disabled={!isEditable}
            />
          </Field>
          <Field label="To" htmlFor="tf-to">
            <input
              id="tf-to"
              type="date"
              value={toDate}
              onChange={(e) => setToDate(e.target.value)}
              disabled={!isEditable}
            />
          </Field>
        </div>

        {strategy && (
          <div className="model-state">
            {strategy.last_trained_at ? (
              <StatusDot tone="positive">Trained {dateTime(strategy.last_trained_at)}</StatusDot>
            ) : (
              <StatusDot>
                {isTraining ? 'Training takes a few minutes' : 'Not trained yet'}
              </StatusDot>
            )}
            <div className="model-state__actions">
              {strategy.last_trained_at && (
                <button
                  type="button"
                  className="btn btn--ghost btn--sm"
                  onClick={() => onDeleteModel(strategy.id)}
                  disabled={!isEditable || isTraining}
                >
                  Delete model
                </button>
              )}
              <button
                type="button"
                className="btn btn--secondary btn--sm"
                onClick={handleTrain}
                disabled={!isEditable || isTraining}
              >
                {isTraining
                  ? 'Training…'
                  : strategy.last_trained_at
                    ? 'Train again'
                    : 'Train model'}
              </button>
            </div>
          </div>
        )}
        {!strategy && (
          <p className="field__help">Create the strategy first, then train its network.</p>
        )}
      </FormSection>

      <FormSection step={3} title="Order size and automation">
        <div className="form-grid form-grid--3">
          <OrderSize
            id="tf-size"
            amount={tradeAmount}
            onAmount={setTradeAmount}
            sizeBy={sizeBy}
            onSizeBy={setSizeBy}
            disabled={!isEditable}
          />
          <Field label="Mode" htmlFor="tf-mode">
            <select
              id="tf-mode"
              value={automationMode}
              onChange={(e) => setAutomationMode(e.target.value)}
              disabled={!isEditable}
            >
              {AUTOMATION_MODES.map((mode) => (
                <option key={mode.value} value={mode.value}>
                  {mode.label}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <p className="field__help">{automationHelp(automationMode)}</p>
      </FormSection>

      <EditorActions
        strategy={strategy}
        disabled={!isEditable}
        saving={saving}
        onDelete={onDelete}
      />
    </Card>
  );
};

export default TensorFlowStrategyForm;

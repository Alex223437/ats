import { useState, useEffect } from 'react';
import { toast } from 'react-hot-toast';
import { fetchUserStocks } from '../../services/stockService';
import { fetchStrategyTickers, setStrategyTickers } from '../../services/strategyService';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Segmented from '@/components/ui/Segmented';
import StatusDot from '@/components/ui/StatusDot';
import { dateTime } from '@/utils/format';
import { FormSection, TickerPicker } from './StrategyForm';
import { AUTOMATION_MODES, automationHelp } from './strategyText';
import './StrategyForm.scss';

const SIZE_OPTIONS = [
  { value: 'shares', label: 'Shares' },
  { value: 'dollars', label: 'Dollars' },
  { value: 'percent', label: '% of balance' },
];

const TensorFlowStrategyForm = ({ strategy, onSave, onTrain, onDeleteModel }) => {
  const [title, setTitle] = useState('');
  const [availableTickers, setAvailableTickers] = useState([]);
  const [selectedTicker, setSelectedTicker] = useState('');
  const [selectedTickers, setSelectedTickers] = useState([]);
  const [fromDate, setFromDate] = useState('2024-01-01');
  const [toDate, setToDate] = useState('2025-03-01');
  const [isTraining, setIsTraining] = useState(false);
  const [saving, setSaving] = useState(false);
  const [tradeAmount, setTradeAmount] = useState(1);
  const [useNotional, setUseNotional] = useState(false);
  const [useBalancePercent, setUseBalancePercent] = useState(false);
  const [automationMode, setAutomationMode] = useState('NotifyOnly');
  const isEditable = !strategy?.is_enabled;

  useEffect(() => {
    const init = async () => {
      const tickers = await fetchUserStocks();
      setAvailableTickers(tickers || []);
      if (strategy) {
        setTitle(strategy.title || '');
        setSelectedTicker(strategy.training_ticker || '');
        setFromDate(strategy.training_from_date || '2024-01-01');
        setToDate(strategy.training_to_date || '2025-03-01');
        setAutomationMode(strategy.automation_mode || 'NotifyOnly');
        setTradeAmount(strategy.trade_amount || 1);
        setUseNotional(strategy.use_notional ?? false);
        setUseBalancePercent(strategy.use_balance_percent ?? false);
        const tickersLinked = await fetchStrategyTickers(strategy.id);
        setSelectedTickers(Array.isArray(tickersLinked) ? tickersLinked : []);
      }
    };
    init();
  }, [strategy]);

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
      const saved = await onSave({
        title,
        training_ticker: selectedTicker,
        training_from_date: fromDate,
        training_to_date: toDate,
        automation_mode: automationMode,
        trade_amount: tradeAmount,
        use_notional: useNotional,
        use_balance_percent: useBalancePercent,
        strategy_type: 'ml_tf',
      });
      if (saved?.id && selectedTickers.length) {
        await setStrategyTickers(saved.id, selectedTickers);
      }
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
      title={strategy ? strategy.title : 'New model strategy'}
      subtitle="Machine learning model (TensorFlow)"
    >
      {strategy?.is_enabled && (
        <p className="editor__notice">This strategy is running. Stop it to change its settings.</p>
      )}

      <FormSection step={1} title="Name and tickers">
        <Field label="Name" htmlFor="tf-title">
          <input id="tf-title" type="text" value={title} onChange={(e) => setTitle(e.target.value)} disabled={!isEditable} />
        </Field>
        <Field label="Tickers to trade" help="The trained model gives signals for each selected ticker.">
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
        hint="The model learns from the daily prices of one ticker in this period. Train it again after you change the data."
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
            <input id="tf-from" type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} disabled={!isEditable} />
          </Field>
          <Field label="To" htmlFor="tf-to">
            <input id="tf-to" type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} disabled={!isEditable} />
          </Field>
        </div>

        {strategy && (
          <div className="model-state">
            {strategy.last_trained_at ? (
              <StatusDot tone="positive">Trained {dateTime(strategy.last_trained_at)}</StatusDot>
            ) : (
              <StatusDot>Not trained yet</StatusDot>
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
                {isTraining ? 'Training…' : strategy.last_trained_at ? 'Train again' : 'Train model'}
              </button>
            </div>
          </div>
        )}
        {!strategy && <p className="field__help">Save the strategy first, then train its model.</p>}
      </FormSection>

      <FormSection step={3} title="Order size and automation">
        <div className="form-grid">
          <Field label="Size of each order">
            <Segmented
              size="sm"
              label="Size in"
              value={sizeBy}
              onChange={setSizeBy}
              disabled={!isEditable}
              options={SIZE_OPTIONS}
            />
            <div className="input-unit">
              <input
                aria-label="Size of each order"
                type="number"
                min="0"
                step="any"
                value={tradeAmount}
                onChange={(e) => setTradeAmount(Number(e.target.value))}
                disabled={!isEditable}
              />
              <span className="input-unit__text">
                {sizeBy === 'shares' ? 'shares' : sizeBy === 'dollars' ? 'USD' : '%'}
              </span>
            </div>
          </Field>
          <Field label="Mode" htmlFor="tf-mode" help={automationHelp(automationMode)}>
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
      </FormSection>

      <div className="editor__actions">
        <button type="submit" className="btn btn--primary" disabled={!isEditable || saving}>
          {saving ? 'Saving…' : strategy ? 'Save changes' : 'Create strategy'}
        </button>
      </div>
    </Card>
  );
};

export default TensorFlowStrategyForm;

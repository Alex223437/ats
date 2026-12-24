import { useState, useEffect } from 'react';
import { toast } from 'react-hot-toast';
import { fetchUserStocks } from '../../services/stockService';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import StatusDot from '@/components/ui/StatusDot';
import { dateTime } from '@/utils/format';
import EditorActions from './EditorActions';
import OrderSize, { isWholeShares, ShortSelling } from './OrderSize';
import { reasonOf } from '@/utils/errors';
import { FormSection } from './StrategyForm';
import { ALERTS, AUTOMATION_MODES, automationHelp, modeOf } from './strategyText';
import { t } from '@/i18n';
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
  const [fromDate, setFromDate] = useState(strategy?.training_from_date || period.from);
  const [toDate, setToDate] = useState(strategy?.training_to_date || period.to);
  const [isTraining, setIsTraining] = useState(false);
  const [saving, setSaving] = useState(false);
  const [tradeAmount, setTradeAmount] = useState(strategy?.trade_amount || 1);
  const [useNotional, setUseNotional] = useState(strategy?.use_notional ?? false);
  const [useBalancePercent, setUseBalancePercent] = useState(
    strategy?.use_balance_percent ?? false
  );
  const [automationMode, setAutomationMode] = useState(strategy ? modeOf(strategy) : ALERTS);
  const [allowShort, setAllowShort] = useState(strategy?.allow_short ?? false);
  const isEditable = !strategy?.is_enabled;

  useEffect(() => {
    fetchUserStocks()
      .then(setAvailableTickers)
      .catch(() => toast.error(t('Could not load your watchlist')));
  }, []);

  const sizeBy = useNotional ? 'dollars' : useBalancePercent ? 'percent' : 'shares';
  const wholeShares = isWholeShares(sizeBy, tradeAmount);
  const setSizeBy = (value) => {
    setUseNotional(value === 'dollars');
    setUseBalancePercent(value === 'percent');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!title.trim()) return toast.error(t('Give the strategy a name'));
    if (!selectedTicker) return toast.error(t('Pick the ticker the network learns and trades'));
    if (!(tradeAmount > 0)) return toast.error(t('Set the size of each purchase'));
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
        allow_short: wholeShares && allowShort,
        strategy_type: 'ml_tf',
      };
      await onSave(settings, [selectedTicker]);
      toast.success(t('{title} saved', { title }));
    } catch (err) {
      toast.error(reasonOf(err, t('The strategy was not saved, try again')));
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
      title={strategy ? strategy.title : t('New strategy')}
      subtitle={t('Buys and sells on the signals of a neural network you train')}
      actions={typeSwitch}
    >
      {strategy?.is_enabled && (
        <p className="editor__notice">
          {t('This strategy is running. Stop it to change its settings.')}
        </p>
      )}

      <FormSection step={1} title={t('Name and ticker')}>
        <Field label={t('Name')} htmlFor="tf-title">
          <input
            id="tf-title"
            type="text"
            value={title}
            placeholder={t('Network on SPY')}
            onChange={(e) => setTitle(e.target.value)}
            disabled={!isEditable}
          />
        </Field>
        <Field
          label={t('Ticker')}
          htmlFor="tf-ticker"
          help={
            availableTickers.length
              ? t('The network learns the prices of this ticker and trades it.')
              : t('Your watchlist is empty. Add tickers on the dashboard first.')
          }
        >
          <select
            id="tf-ticker"
            value={selectedTicker}
            onChange={(e) => setSelectedTicker(e.target.value)}
            disabled={!isEditable}
          >
            <option value="">{t('Pick a ticker')}</option>
            {availableTickers.map((ticker) => (
              <option key={ticker} value={ticker}>
                {ticker}
              </option>
            ))}
          </select>
        </Field>
      </FormSection>

      <FormSection
        step={2}
        title={t('Training')}
        hint={t(
          'The network learns from hourly prices of its ticker in this period. After a change of the ticker or the period it has to be trained again.'
        )}
      >
        <div className="form-grid form-grid--3">
          <Field label={t('From')} htmlFor="tf-from">
            <input
              id="tf-from"
              type="date"
              value={fromDate}
              onChange={(e) => setFromDate(e.target.value)}
              disabled={!isEditable}
            />
          </Field>
          <Field label={t('To')} htmlFor="tf-to">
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
              <StatusDot tone="positive">
                {t('Trained {date}', { date: dateTime(strategy.last_trained_at) })}
              </StatusDot>
            ) : (
              <StatusDot>
                {isTraining ? t('Training takes a minute or two') : t('Not trained yet')}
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
                  {t('Delete network')}
                </button>
              )}
              <button
                type="button"
                className="btn btn--secondary btn--sm"
                onClick={handleTrain}
                disabled={!isEditable || isTraining}
              >
                {isTraining
                  ? t('Training…')
                  : strategy.last_trained_at
                    ? t('Train again')
                    : t('Train network')}
              </button>
            </div>
          </div>
        )}
        {!strategy && (
          <p className="field__help">{t('Create the strategy first, then train its network.')}</p>
        )}
      </FormSection>

      <FormSection step={3} title={t('Order size and automation')}>
        <div className="form-grid form-grid--3">
          <OrderSize
            id="tf-size"
            amount={tradeAmount}
            onAmount={setTradeAmount}
            sizeBy={sizeBy}
            onSizeBy={setSizeBy}
            disabled={!isEditable}
          />
          <Field label={t('Mode')} htmlFor="tf-mode">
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
        {wholeShares && (
          <ShortSelling checked={allowShort} onChange={setAllowShort} disabled={!isEditable} />
        )}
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

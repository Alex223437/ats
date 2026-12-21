import { useState, useEffect } from 'react';
import { Plus, X } from 'lucide-react';
import { toast } from 'react-hot-toast';
import { fetchUserStocks } from '../../services/stockService';
import { fetchStrategyTickers, setStrategyTickers } from '../../services/strategyService';
import { fetchTradingPreferences } from '../../services/tradeService';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Hint from '@/components/ui/Hint';
import Segmented from '@/components/ui/Segmented';
import ConfirmModal from '@/components/ModalComponent/ConfirmModal';
import {
  INDICATORS,
  OPERATORS,
  operatorWord,
  AUTOMATION_MODES,
  automationHelp,
  CHECK_FREQUENCIES,
  TIMEFRAMES,
} from './strategyText';
import './StrategyForm.scss';

const SIZE_OPTIONS = [
  { value: 'shares', label: 'Shares' },
  { value: 'dollars', label: 'Dollars' },
  { value: 'percent', label: '% of balance' },
];

/** One numbered part of the editor. */
export const FormSection = ({ step, title, hint, children }) => (
  <fieldset className="form-section">
    <legend className="form-section__title">
      <span className="form-section__step">{step}</span>
      {title}
      {hint && <Hint>{hint}</Hint>}
    </legend>
    <div className="form-section__body">{children}</div>
  </fieldset>
);

/** Ticker chips from the watchlist. */
export const TickerPicker = ({ tickers, selected, onChange, disabled }) =>
  tickers.length === 0 ? (
    <p className="field__help">Your watchlist is empty. Add tickers on the dashboard first.</p>
  ) : (
    <div className="chips" role="group" aria-label="Tickers">
      {tickers.map((ticker) => {
        const on = selected.includes(ticker);
        return (
          <button
            key={ticker}
            type="button"
            className={`chip${on ? ' is-on' : ''}`}
            aria-pressed={on}
            disabled={disabled}
            onClick={() => onChange(on ? selected.filter((t) => t !== ticker) : [...selected, ticker])}
          >
            {ticker}
          </button>
        );
      })}
    </div>
  );

const StrategyForm = ({ strategy, onSave, onDelete }) => {
  const [title, setTitle] = useState('');
  const [buySignals, setBuySignals] = useState([]);
  const [sellSignals, setSellSignals] = useState([]);
  const [marketCheckFrequency, setMarketCheckFrequency] = useState('1 Hour');
  const [automationMode, setAutomationMode] = useState('SemiAuto');
  const [availableTickers, setAvailableTickers] = useState([]);
  const [selectedTickers, setSelectedTickers] = useState([]);
  const [signalLogic, setSignalLogic] = useState('AND');
  const [confirmationCandles, setConfirmationCandles] = useState(1);
  const [orderType, setOrderType] = useState('market');
  const [tradeAmount, setTradeAmount] = useState(100);
  const [useNotional, setUseNotional] = useState(false);
  const [useBalancePercent, setUseBalancePercent] = useState(false);
  const [stopLoss, setStopLoss] = useState();
  const [takeProfit, setTakeProfit] = useState();
  const [slTpIsPercent, setSlTpIsPercent] = useState(true);
  const [defaultTimeframe, setDefaultTimeframe] = useState('1H');
  const [saving, setSaving] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const isEditable = !strategy?.is_enabled;

  useEffect(() => {
    const init = async () => {
      const userTickers = await fetchUserStocks();
      setAvailableTickers(userTickers || []);

      if (strategy) {
        setTitle(strategy.title);
        setBuySignals((strategy.buy_signals || []).map((s) => ({ ...s })));
        setSellSignals((strategy.sell_signals || []).map((s) => ({ ...s })));
        setMarketCheckFrequency(strategy.market_check_frequency);
        setAutomationMode(strategy.automation_mode);
        setSignalLogic(strategy.signal_logic || 'AND');
        setConfirmationCandles(strategy.confirmation_candles || 1);
        setOrderType(strategy.order_type || 'market');
        setTradeAmount(strategy.trade_amount || 100);
        setUseNotional(strategy.use_notional ?? false);
        setUseBalancePercent(strategy.use_balance_percent ?? false);
        setStopLoss(strategy.stop_loss ?? null);
        setTakeProfit(strategy.take_profit ?? null);
        setSlTpIsPercent(strategy.sl_tp_is_percent ?? true);
        setDefaultTimeframe(strategy.default_timeframe || '1H');

        const strategyTickers = await fetchStrategyTickers(strategy.id);
        setSelectedTickers(Array.isArray(strategyTickers) ? strategyTickers : []);
      } else {
        try {
          const preferences = await fetchTradingPreferences();
          setTitle('');
          setBuySignals([{ indicator: 'RSI', operator: '<', value: 30 }]);
          setSellSignals([{ indicator: 'RSI', operator: '>', value: 70 }]);
          setMarketCheckFrequency('1 Hour');
          setAutomationMode(preferences.auto_trading_enabled ? 'FullAuto' : 'NotifyOnly');
          setSelectedTickers([]);
          setTradeAmount(preferences.default_trade_amount);
          setUseBalancePercent(preferences.use_percentage);
          setUseNotional(!preferences.use_percentage);
          setStopLoss(preferences.default_stop_loss ?? null);
          setTakeProfit(preferences.default_take_profit ?? null);
          setDefaultTimeframe(preferences.default_timeframe);
        } catch {
          toast.error('Could not load your trading defaults');
        }
      }
    };

    init();
  }, [strategy]);

  const signalsOf = (type) => (type === 'buy' ? buySignals : sellSignals);
  const setSignalsOf = (type, list) => (type === 'buy' ? setBuySignals(list) : setSellSignals(list));

  const handleSignalChange = (type, index, field, value) => {
    const list = signalsOf(type).map((s, i) => {
      if (i !== index) return s;
      // A new indicator starts from its usual threshold: its scale differs from the old one.
      if (field === 'indicator') return { indicator: value, ...INDICATORS[value].defaults[type] };
      return { ...s, [field]: field === 'value' ? Number(value) : value };
    });
    setSignalsOf(type, list);
  };

  const handleAddSignal = (type) =>
    setSignalsOf(type, [...signalsOf(type), { indicator: 'RSI', ...INDICATORS.RSI.defaults[type] }]);

  const handleRemoveSignal = (type, index) =>
    setSignalsOf(type, signalsOf(type).filter((_, i) => i !== index));

  const sizeBy = useNotional ? 'dollars' : useBalancePercent ? 'percent' : 'shares';
  const setSizeBy = (value) => {
    setUseNotional(value === 'dollars');
    setUseBalancePercent(value === 'percent');
    if (value !== 'shares') {
      setStopLoss(undefined);
      setTakeProfit(undefined);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!title.trim()) return toast.error('Give the strategy a name');
    if (buySignals.length === 0 && sellSignals.length === 0) {
      return toast.error('Add at least one rule for buying or selling');
    }

    const riskAllowed = !useNotional && !useBalancePercent;
    setSaving(true);
    try {
      const saved = await onSave({
        title,
        buy_signals: buySignals,
        sell_signals: sellSignals,
        market_check_frequency: marketCheckFrequency,
        automation_mode: automationMode,
        signal_logic: signalLogic,
        confirmation_candles: confirmationCandles,
        order_type: orderType,
        trade_amount: tradeAmount,
        use_notional: useNotional,
        use_balance_percent: useBalancePercent,
        stop_loss: riskAllowed ? stopLoss : null,
        take_profit: riskAllowed ? takeProfit : null,
        sl_tp_is_percent: slTpIsPercent,
        default_timeframe: defaultTimeframe,
        strategy_type: 'custom',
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

  const renderRules = (type) => (
    <div className="rules">
      {signalsOf(type).length === 0 && (
        <p className="field__help">
          No {type === 'buy' ? 'buy' : 'sell'} rule: the strategy never {type === 'buy' ? 'buys' : 'sells'}.
        </p>
      )}
      {signalsOf(type).map((signal, index) => {
        const known = Boolean(INDICATORS[signal.indicator]);
        const indicator = INDICATORS[signal.indicator] || INDICATORS.RSI;
        return (
          <div key={index} className="rule">
            <div className="rule__controls">
              <select
                aria-label="Indicator"
                disabled={!isEditable}
                value={signal.indicator}
                onChange={(e) => handleSignalChange(type, index, 'indicator', e.target.value)}
              >
                {!known && (
                  <option value={signal.indicator} disabled>
                    {signal.indicator} (no longer supported)
                  </option>
                )}
                {Object.entries(INDICATORS).map(([value, { label }]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
              <select
                aria-label="Comparison"
                disabled={!isEditable}
                value={signal.operator || '>'}
                onChange={(e) => handleSignalChange(type, index, 'operator', e.target.value)}
              >
                {OPERATORS.map((op) => (
                  <option key={op.value} value={op.value}>
                    {op.label}
                  </option>
                ))}
              </select>
              <div className="input-unit">
                <input
                  aria-label="Value"
                  disabled={!isEditable}
                  type="number"
                  step="any"
                  value={signal.value}
                  onChange={(e) => handleSignalChange(type, index, 'value', e.target.value)}
                />
                {indicator.unit && <span className="input-unit__text">{indicator.unit}</span>}
              </div>
              <button
                type="button"
                className="icon-btn"
                disabled={!isEditable}
                onClick={() => handleRemoveSignal(type, index)}
                aria-label="Remove rule"
                title="Remove rule"
              >
                <X aria-hidden="true" />
              </button>
            </div>
            <p className="rule__sentence">
              {known
                ? `${type === 'buy' ? 'Buy' : 'Sell'} when ${indicator.sentence(operatorWord(signal.operator), signal.value)}.`
                : 'This rule never holds: its indicator is no longer supported. Choose another one.'}
            </p>
          </div>
        );
      })}
      <button
        type="button"
        className="btn btn--ghost btn--sm rules__add"
        onClick={() => handleAddSignal(type)}
        disabled={!isEditable}
      >
        <Plus aria-hidden="true" />
        Add rule
      </button>
    </div>
  );

  const indicatorHelp = Object.values(INDICATORS)
    .map((i) => `${i.label}: ${i.help}`)
    .join(' ');

  return (
    <Card
      as="form"
      className="editor"
      onSubmit={handleSubmit}
      title={strategy ? strategy.title : 'New strategy'}
      subtitle="Rules on technical indicators"
    >
      {strategy?.is_enabled && (
        <p className="editor__notice">This strategy is running. Stop it to change its settings.</p>
      )}

      <FormSection step={1} title="Name and tickers">
        <Field label="Name" htmlFor="strategy-title">
          <input
            id="strategy-title"
            type="text"
            value={title}
            placeholder="RSI rebound on ETFs"
            onChange={(e) => setTitle(e.target.value)}
            disabled={!isEditable}
          />
        </Field>
        <Field label="Tickers" help="The strategy checks each selected ticker of your watchlist.">
          <TickerPicker
            tickers={availableTickers}
            selected={selectedTickers}
            onChange={setSelectedTickers}
            disabled={!isEditable}
          />
        </Field>
      </FormSection>

      <FormSection step={2} title="When to buy" hint={indicatorHelp}>
        {renderRules('buy')}
      </FormSection>

      <FormSection step={3} title="When to sell" hint={indicatorHelp}>
        {renderRules('sell')}
        <div className="form-grid">
          <Field
            label="Rules combine"
            hint="With several rules: all of them must hold (AND) or any one is enough (OR)."
          >
            <Segmented
              size="sm"
              label="Rules combine"
              value={signalLogic}
              onChange={setSignalLogic}
              disabled={!isEditable}
              options={[
                { value: 'AND', label: 'All rules' },
                { value: 'OR', label: 'Any rule' },
              ]}
            />
          </Field>
          <Field
            label="Confirm over"
            htmlFor="strategy-confirm"
            hint="How many bars in a row the rule must hold before the signal counts. More bars mean fewer, later signals."
          >
            <div className="input-unit">
              <input
                id="strategy-confirm"
                disabled={!isEditable}
                type="number"
                min="1"
                value={confirmationCandles}
                onChange={(e) => setConfirmationCandles(Number(e.target.value))}
              />
              <span className="input-unit__text">bars</span>
            </div>
          </Field>
        </div>
      </FormSection>

      <FormSection step={4} title="Order size and risk">
        <div className="form-grid">
          <Field
            label="Order type"
            htmlFor="strategy-order-type"
            hint="Market fills at once at the best price. Limit fills only at your price or better. Stop and trailing stop wait for the price to move first."
          >
            <select
              id="strategy-order-type"
              value={orderType}
              onChange={(e) => setOrderType(e.target.value)}
              disabled={!isEditable}
            >
              <option value="market">Market</option>
              <option value="limit">Limit</option>
              <option value="stop">Stop</option>
              <option value="trailing_stop">Trailing stop</option>
            </select>
          </Field>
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
                disabled={!isEditable}
                value={tradeAmount ?? ''}
                onChange={(e) => setTradeAmount(Number(e.target.value))}
              />
              <span className="input-unit__text">
                {sizeBy === 'shares' ? 'shares' : sizeBy === 'dollars' ? 'USD' : '%'}
              </span>
            </div>
          </Field>
        </div>

        <div className="form-grid form-grid--3">
          <Field
            label="Stop loss"
            htmlFor="strategy-sl"
            hint="Sells automatically if the price falls this far below the entry price."
          >
            <input
              id="strategy-sl"
              type="number"
              min="0"
              step="any"
              placeholder="Off"
              disabled={!isEditable || sizeBy !== 'shares'}
              value={stopLoss ?? ''}
              onChange={(e) => setStopLoss(e.target.value === '' ? null : Number(e.target.value))}
            />
          </Field>
          <Field
            label="Take profit"
            htmlFor="strategy-tp"
            hint="Sells automatically once the price rises this far above the entry price."
          >
            <input
              id="strategy-tp"
              type="number"
              min="0"
              step="any"
              placeholder="Off"
              disabled={!isEditable || sizeBy !== 'shares'}
              value={takeProfit ?? ''}
              onChange={(e) => setTakeProfit(e.target.value === '' ? null : Number(e.target.value))}
            />
          </Field>
          <Field label="Measured in">
            <Segmented
              size="sm"
              label="Stop loss and take profit in"
              value={slTpIsPercent ? 'percent' : 'dollars'}
              onChange={(v) => setSlTpIsPercent(v === 'percent')}
              disabled={!isEditable || sizeBy !== 'shares'}
              options={[
                { value: 'percent', label: '%' },
                { value: 'dollars', label: 'USD' },
              ]}
            />
          </Field>
        </div>
        {sizeBy !== 'shares' && (
          <p className="field__help">Stop loss and take profit work only with a size in shares.</p>
        )}
      </FormSection>

      <FormSection step={5} title="Automation">
        <div className="form-grid form-grid--3">
          <Field label="Mode" htmlFor="strategy-mode" help={automationHelp(automationMode)}>
            <select
              id="strategy-mode"
              disabled={!isEditable}
              value={automationMode}
              onChange={(e) => setAutomationMode(e.target.value)}
            >
              {AUTOMATION_MODES.map((mode) => (
                <option key={mode.value} value={mode.value}>
                  {mode.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Check every" htmlFor="strategy-frequency">
            <select
              id="strategy-frequency"
              disabled={!isEditable}
              value={marketCheckFrequency}
              onChange={(e) => setMarketCheckFrequency(e.target.value)}
            >
              {CHECK_FREQUENCIES.map((f) => (
                <option key={f} value={f}>
                  {f.toLowerCase()}
                </option>
              ))}
            </select>
          </Field>
          <Field
            label="Bar size"
            htmlFor="strategy-timeframe"
            hint="The length of one price bar the indicators are computed from."
          >
            <select
              id="strategy-timeframe"
              disabled={!isEditable}
              value={defaultTimeframe}
              onChange={(e) => setDefaultTimeframe(e.target.value)}
            >
              {TIMEFRAMES.map((tf) => (
                <option key={tf.value} value={tf.value}>
                  {tf.label}
                </option>
              ))}
            </select>
          </Field>
        </div>
      </FormSection>

      <div className="editor__actions">
        {strategy && (
          <button
            type="button"
            className="btn btn--danger"
            disabled={!isEditable}
            onClick={() => setConfirmDelete(true)}
          >
            Delete
          </button>
        )}
        <button type="submit" className="btn btn--primary" disabled={!isEditable || saving}>
          {saving ? 'Saving…' : strategy ? 'Save changes' : 'Create strategy'}
        </button>
      </div>

      <ConfirmModal
        isOpen={confirmDelete}
        title={`Delete ${strategy?.title}?`}
        message="The strategy and its settings are removed. This cannot be undone."
        confirmText="Delete"
        onConfirm={() => {
          setConfirmDelete(false);
          onDelete(strategy.id);
        }}
        onCancel={() => setConfirmDelete(false)}
      />
    </Card>
  );
};

export default StrategyForm;

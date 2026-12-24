import { useState, useEffect } from 'react';
import { Plus, X } from 'lucide-react';
import { toast } from 'react-hot-toast';
import { fetchUserStocks } from '../../services/stockService';
import { fetchTradingPreferences } from '../../services/tradeService';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Hint from '@/components/ui/Hint';
import Segmented from '@/components/ui/Segmented';
import EditorActions from './EditorActions';
import OrderSize, { isWholeShares, ShortSelling } from './OrderSize';
import { reasonOf } from '@/utils/errors';
import {
  ALERTS,
  INDICATORS,
  OPERATORS,
  operatorWord,
  AUTOMATION_MODES,
  automationHelp,
  modeOf,
  CHECK_FREQUENCIES,
  TIMEFRAMES,
} from './strategyText';
import { plural, t } from '@/i18n';
import { plainNumber } from '@/utils/format';
import './StrategyForm.scss';

/** The rule in words: "Buy when RSI over 14 bars is below 30." */
const sentenceOf = (type, indicator, { operator, value }) => {
  const condition = indicator.sentence(operatorWord(operator), plainNumber(value));
  return type === 'buy'
    ? t('Buy when {condition}.', { condition })
    : t('Sell when {condition}.', { condition });
};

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
    <p className="field__help">
      {t('Your watchlist is empty. Add tickers on the dashboard first.')}
    </p>
  ) : (
    <div className="chips" role="group" aria-label={t('Tickers')}>
      {tickers.map((ticker) => {
        const on = selected.includes(ticker);
        return (
          <button
            key={ticker}
            type="button"
            className={`chip${on ? ' is-on' : ''}`}
            aria-pressed={on}
            disabled={disabled}
            onClick={() =>
              onChange(on ? selected.filter((other) => other !== ticker) : [...selected, ticker])
            }
          >
            {ticker}
          </button>
        );
      })}
    </div>
  );

const StrategyForm = ({ strategy, onSave, onDelete, typeSwitch }) => {
  const [title, setTitle] = useState('');
  const [buySignals, setBuySignals] = useState([]);
  const [sellSignals, setSellSignals] = useState([]);
  const [marketCheckFrequency, setMarketCheckFrequency] = useState('1 Hour');
  const [automationMode, setAutomationMode] = useState(ALERTS);
  const [availableTickers, setAvailableTickers] = useState([]);
  const [selectedTickers, setSelectedTickers] = useState([]);
  const [signalLogic, setSignalLogic] = useState('AND');
  const [confirmationCandles, setConfirmationCandles] = useState(1);
  const [allowShort, setAllowShort] = useState(false);
  const [tradeAmount, setTradeAmount] = useState(100);
  const [useNotional, setUseNotional] = useState(false);
  const [useBalancePercent, setUseBalancePercent] = useState(false);
  const [stopLoss, setStopLoss] = useState();
  const [takeProfit, setTakeProfit] = useState();
  const [slTpIsPercent, setSlTpIsPercent] = useState(true);
  const [defaultTimeframe, setDefaultTimeframe] = useState('1H');
  const [saving, setSaving] = useState(false);
  const isEditable = !strategy?.is_enabled;

  useEffect(() => {
    fetchUserStocks()
      .then(setAvailableTickers)
      .catch(() => toast.error(t('Could not load your watchlist')));
  }, []);

  useEffect(() => {
    const init = async () => {
      if (strategy) {
        setTitle(strategy.title);
        setBuySignals((strategy.buy_signals || []).map((s) => ({ ...s })));
        setSellSignals((strategy.sell_signals || []).map((s) => ({ ...s })));
        setMarketCheckFrequency(strategy.market_check_frequency);
        setAutomationMode(modeOf(strategy));
        setSignalLogic(strategy.signal_logic || 'AND');
        setConfirmationCandles(strategy.confirmation_candles || 1);
        setAllowShort(strategy.allow_short);
        setTradeAmount(strategy.trade_amount || 100);
        setUseNotional(strategy.use_notional ?? false);
        setUseBalancePercent(strategy.use_balance_percent ?? false);
        setStopLoss(strategy.stop_loss ?? null);
        setTakeProfit(strategy.take_profit ?? null);
        setSlTpIsPercent(strategy.sl_tp_is_percent ?? true);
        setDefaultTimeframe(strategy.default_timeframe || '1H');
        setSelectedTickers(strategy.tickers || []);
      } else {
        try {
          const preferences = await fetchTradingPreferences();
          setTitle('');
          setBuySignals([{ indicator: 'RSI', operator: '<', value: 30 }]);
          setSellSignals([{ indicator: 'RSI', operator: '>', value: 70 }]);
          setMarketCheckFrequency('1 Hour');
          setAutomationMode(preferences.auto_trading_enabled ? 'FullAuto' : ALERTS);
          setAllowShort(false);
          setSelectedTickers([]);
          setTradeAmount(preferences.default_trade_amount);
          setUseBalancePercent(preferences.use_percentage);
          setUseNotional(!preferences.use_percentage);
          setStopLoss(preferences.default_stop_loss ?? null);
          setTakeProfit(preferences.default_take_profit ?? null);
          setDefaultTimeframe(preferences.default_timeframe);
        } catch {
          toast.error(t('Could not load your trading defaults'));
        }
      }
    };

    init();
  }, [strategy]);

  const signalsOf = (type) => (type === 'buy' ? buySignals : sellSignals);
  const setSignalsOf = (type, list) =>
    type === 'buy' ? setBuySignals(list) : setSellSignals(list);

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
    setSignalsOf(type, [
      ...signalsOf(type),
      { indicator: 'RSI', ...INDICATORS.RSI.defaults[type] },
    ]);

  const handleRemoveSignal = (type, index) =>
    setSignalsOf(
      type,
      signalsOf(type).filter((_, i) => i !== index)
    );

  const sizeBy = useNotional ? 'dollars' : useBalancePercent ? 'percent' : 'shares';
  const wholeShares = isWholeShares(sizeBy, tradeAmount);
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
    if (!title.trim()) return toast.error(t('Give the strategy a name'));
    if (buySignals.length === 0 && sellSignals.length === 0) {
      return toast.error(t('Add at least one rule for buying or selling'));
    }
    if (!(tradeAmount > 0)) return toast.error(t('Set the size of each purchase'));

    setSaving(true);
    try {
      const settings = {
        title,
        buy_signals: buySignals,
        sell_signals: sellSignals,
        market_check_frequency: marketCheckFrequency,
        automation_mode: automationMode,
        signal_logic: signalLogic,
        confirmation_candles: confirmationCandles,
        trade_amount: tradeAmount,
        use_notional: useNotional,
        use_balance_percent: useBalancePercent,
        allow_short: wholeShares && allowShort,
        stop_loss: wholeShares ? stopLoss : null,
        take_profit: wholeShares ? takeProfit : null,
        sl_tp_is_percent: slTpIsPercent,
        default_timeframe: defaultTimeframe,
        strategy_type: 'custom',
      };
      await onSave(settings, selectedTickers);
      toast.success(t('{title} saved', { title }));
    } catch (err) {
      toast.error(reasonOf(err, t('The strategy was not saved, try again')));
    } finally {
      setSaving(false);
    }
  };

  const renderRules = (type) => (
    <div className="rules">
      {signalsOf(type).length === 0 && (
        <p className="field__help">
          {type === 'buy'
            ? t('No buy rule: the strategy never buys.')
            : t('No sell rule: the strategy never sells.')}
        </p>
      )}
      {signalsOf(type).map((signal, index) => {
        const known = Boolean(INDICATORS[signal.indicator]);
        const indicator = INDICATORS[signal.indicator] || INDICATORS.RSI;
        return (
          <div key={index} className="rule">
            <div className="rule__controls">
              <select
                aria-label={t('Indicator')}
                disabled={!isEditable}
                value={signal.indicator}
                onChange={(e) => handleSignalChange(type, index, 'indicator', e.target.value)}
              >
                {!known && (
                  <option value={signal.indicator} disabled>
                    {t('{indicator} (no longer supported)', { indicator: signal.indicator })}
                  </option>
                )}
                {Object.entries(INDICATORS).map(([value, { label }]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
              <select
                aria-label={t('Comparison')}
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
              <div className="rule__value">
                <div className="input-unit">
                  <input
                    aria-label={t('Value')}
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
                  aria-label={t('Remove rule')}
                  title={t('Remove rule')}
                >
                  <X aria-hidden="true" />
                </button>
              </div>
            </div>
            <p className="rule__sentence">
              {known
                ? sentenceOf(type, indicator, signal)
                : t(
                    'This rule never holds: its indicator is no longer supported. Choose another one.'
                  )}{' '}
              {known && <Hint>{indicator.help}</Hint>}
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
        {t('Add rule')}
      </button>
    </div>
  );

  return (
    <Card
      as="form"
      className="editor"
      onSubmit={handleSubmit}
      title={strategy ? strategy.title : t('New strategy')}
      subtitle={t('Buys and sells when its indicator rules are met')}
      actions={typeSwitch}
    >
      {strategy?.is_enabled && (
        <p className="editor__notice">
          {t('This strategy is running. Stop it to change its settings.')}
        </p>
      )}

      <FormSection step={1} title={t('Name and tickers')}>
        <Field label={t('Name')} htmlFor="strategy-title">
          <input
            id="strategy-title"
            type="text"
            value={title}
            placeholder={t('RSI rebound on ETFs')}
            onChange={(e) => setTitle(e.target.value)}
            disabled={!isEditable}
          />
        </Field>
        <Field
          label={t('Tickers')}
          help={availableTickers.length > 0 && t('The strategy checks each ticker you pick here.')}
        >
          <TickerPicker
            tickers={availableTickers}
            selected={selectedTickers}
            onChange={setSelectedTickers}
            disabled={!isEditable}
          />
        </Field>
      </FormSection>

      <FormSection step={2} title={t('When to buy')}>
        {renderRules('buy')}
      </FormSection>

      <FormSection step={3} title={t('When to sell')}>
        {renderRules('sell')}
      </FormSection>

      <FormSection step={4} title={t('Reading the signal')}>
        <div className="form-grid form-grid--3">
          <Field
            label={t('Bar size')}
            htmlFor="strategy-timeframe"
            hint={t('The length of one price bar the indicators are computed from.')}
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
          <Field
            label={t('Rules combine')}
            hint={t('With several rules: all of them must hold, or any one is enough.')}
          >
            <Segmented
              block
              label={t('Rules combine')}
              value={signalLogic}
              onChange={setSignalLogic}
              disabled={!isEditable}
              options={[
                { value: 'AND', label: t('All rules') },
                { value: 'OR', label: t('Any rule') },
              ]}
            />
          </Field>
          <Field
            label={t('Confirm over')}
            htmlFor="strategy-confirm"
            hint={t(
              'How many bars in a row the rule must hold before the signal counts. More bars mean fewer, later signals.'
            )}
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
              <span className="input-unit__text">{plural(confirmationCandles, 'bar', 'bars')}</span>
            </div>
          </Field>
        </div>
      </FormSection>

      <FormSection step={5} title={t('Order size and risk')}>
        <div className="form-grid form-grid--3">
          <OrderSize
            id="strategy-size"
            amount={tradeAmount}
            onAmount={setTradeAmount}
            sizeBy={sizeBy}
            onSizeBy={setSizeBy}
            disabled={!isEditable}
          />
          <Field
            label={t('Stop loss')}
            htmlFor="strategy-sl"
            hint={t('Sells automatically if the price falls this far below the entry price.')}
          >
            <div className="input-unit">
              <input
                id="strategy-sl"
                type="number"
                min="0"
                step="any"
                placeholder={t('Off')}
                disabled={!isEditable || !wholeShares}
                value={(wholeShares && stopLoss) || ''}
                onChange={(e) => setStopLoss(e.target.value === '' ? null : Number(e.target.value))}
              />
              <span className="input-unit__text">{slTpIsPercent ? '%' : 'USD'}</span>
            </div>
          </Field>
          <Field
            label={t('Take profit')}
            htmlFor="strategy-tp"
            hint={t('Sells automatically once the price rises this far above the entry price.')}
          >
            <div className="input-unit">
              <input
                id="strategy-tp"
                type="number"
                min="0"
                step="any"
                placeholder={t('Off')}
                disabled={!isEditable || !wholeShares}
                value={(wholeShares && takeProfit) || ''}
                onChange={(e) =>
                  setTakeProfit(e.target.value === '' ? null : Number(e.target.value))
                }
              />
              <span className="input-unit__text">{slTpIsPercent ? '%' : 'USD'}</span>
            </div>
          </Field>
          <Field label={t('Measured in')}>
            <Segmented
              block
              label={t('Stop loss and take profit in')}
              value={slTpIsPercent ? 'percent' : 'dollars'}
              onChange={(v) => setSlTpIsPercent(v === 'percent')}
              disabled={!isEditable || !wholeShares}
              options={[
                { value: 'percent', label: t('Percent') },
                { value: 'dollars', label: t('Dollars') },
              ]}
            />
          </Field>
        </div>
        {wholeShares ? (
          <ShortSelling checked={allowShort} onChange={setAllowShort} disabled={!isEditable} />
        ) : (
          <p className="field__help">
            {t('Stop loss, take profit and short selling need a size in whole shares.')}
          </p>
        )}
      </FormSection>

      <FormSection step={6} title={t('Automation')}>
        <div className="form-grid form-grid--3">
          <Field label={t('Mode')} htmlFor="strategy-mode" className="form-grid__wide">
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
          <Field label={t('Check every')} htmlFor="strategy-frequency">
            <select
              id="strategy-frequency"
              disabled={!isEditable}
              value={marketCheckFrequency}
              onChange={(e) => setMarketCheckFrequency(e.target.value)}
            >
              {CHECK_FREQUENCIES.map((f) => (
                <option key={f.value} value={f.value}>
                  {f.label}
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

export default StrategyForm;

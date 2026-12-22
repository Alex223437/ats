import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import useSettingsApi from '@/hooks/useSettingsApi';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Segmented from '@/components/ui/Segmented';
import OrderSize from '@/components/StrategyComponent/OrderSize';
import { TIMEFRAMES } from '@/components/StrategyComponent/strategyText';

const TradingPreferencesCard = () => {
  const {
    fetchTradingPreferences,
    updateTradingPreferences,
    tradingPreferences,
    updatingTradingPrefs,
  } = useSettingsApi();

  const [timeframe, setTimeframe] = useState('1Min');
  const [autoTrading, setAutoTrading] = useState(false);
  const [tradeAmount, setTradeAmount] = useState('100');
  const [usePercent, setUsePercent] = useState(false);
  const [stopLoss, setStopLoss] = useState('');
  const [takeProfit, setTakeProfit] = useState('');

  useEffect(() => {
    fetchTradingPreferences();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (tradingPreferences) {
      setTimeframe(tradingPreferences.default_timeframe);
      setAutoTrading(tradingPreferences.auto_trading_enabled);
      setTradeAmount(String(tradingPreferences.default_trade_amount));
      setUsePercent(tradingPreferences.use_percentage);
      setStopLoss(tradingPreferences.default_stop_loss || '');
      setTakeProfit(tradingPreferences.default_take_profit || '');
    }
  }, [tradingPreferences]);

  const handleSave = async (e) => {
    e.preventDefault();
    try {
      await updateTradingPreferences({
        default_timeframe: timeframe,
        auto_trading_enabled: autoTrading,
        default_trade_amount: parseFloat(tradeAmount),
        use_percentage: usePercent,
        default_stop_loss: stopLoss ? parseFloat(stopLoss) : null,
        default_take_profit: takeProfit ? parseFloat(takeProfit) : null,
      });
      toast.success('Defaults saved');
    } catch {
      toast.error('Defaults were not saved, try again');
    }
  };

  return (
    <Card as="form" onSubmit={handleSave}>
      <div className="form-grid form-grid--3">
        <Field
          label="Bar size"
          htmlFor="pref-timeframe"
          hint="The length of one price bar the indicators are computed from."
        >
          <select
            id="pref-timeframe"
            value={timeframe}
            onChange={(e) => setTimeframe(e.target.value)}
          >
            {TIMEFRAMES.map((tf) => (
              <option key={tf.value} value={tf.value}>
                {tf.label}
              </option>
            ))}
          </select>
        </Field>
        <OrderSize
          id="pref-amount"
          amount={tradeAmount}
          onAmount={setTradeAmount}
          sizeBy={usePercent ? 'percent' : 'dollars'}
          onSizeBy={(unit) => setUsePercent(unit === 'percent')}
          units={['dollars', 'percent']}
        />
        <Field
          label="Stop loss"
          htmlFor="pref-sl"
          hint="Sells if the price falls this far below the entry. Works for strategies with a size in shares."
        >
          <div className="input-unit">
            <input
              id="pref-sl"
              type="number"
              min="0"
              step="any"
              placeholder="Off"
              value={stopLoss}
              onChange={(e) => setStopLoss(e.target.value)}
            />
            <span className="input-unit__text">%</span>
          </div>
        </Field>
        <Field
          label="Take profit"
          htmlFor="pref-tp"
          hint="Sells once the price rises this far above the entry. Works for strategies with a size in shares."
        >
          <div className="input-unit">
            <input
              id="pref-tp"
              type="number"
              min="0"
              step="any"
              placeholder="Off"
              value={takeProfit}
              onChange={(e) => setTakeProfit(e.target.value)}
            />
            <span className="input-unit__text">%</span>
          </div>
        </Field>
        <Field label="Place orders automatically">
          <Segmented
            block
            label="Place orders automatically"
            value={autoTrading ? 'on' : 'off'}
            onChange={(v) => setAutoTrading(v === 'on')}
            options={[
              { value: 'off', label: 'No' },
              { value: 'on', label: 'Yes' },
            ]}
          />
        </Field>
      </div>
      <div className="settings-actions">
        <p className="settings-actions__note">
          {autoTrading
            ? 'New strategies place orders on their own.'
            : 'New strategies only record and email signals, you place the orders.'}
        </p>
        <button type="submit" className="btn btn--primary" disabled={updatingTradingPrefs}>
          {updatingTradingPrefs ? 'Saving…' : 'Save defaults'}
        </button>
      </div>
    </Card>
  );
};

export default TradingPreferencesCard;

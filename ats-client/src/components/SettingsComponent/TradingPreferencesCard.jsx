import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import useSettingsApi from '@/hooks/useSettingsApi';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Segmented from '@/components/ui/Segmented';
import { TIMEFRAMES } from '@/components/StrategyComponent/strategyText';

const TradingPreferencesCard = () => {
  const { fetchTradingPreferences, updateTradingPreferences, tradingPreferences, updatingTradingPrefs } =
    useSettingsApi();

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
    <Card
      as="form"
      onSubmit={handleSave}
      title="Defaults for new strategies"
      subtitle="A new strategy starts with these values; each strategy can change them."
    >
      <div className="settings-fields">
        <Field label="Bar size" hint="The length of one price bar the indicators are computed from.">
          <Segmented
            size="sm"
            label="Bar size"
            value={timeframe}
            onChange={setTimeframe}
            options={TIMEFRAMES}
          />
        </Field>
        <Field
          label="Place orders automatically"
          help={
            autoTrading
              ? 'New strategies start in fully automatic mode and place orders on their own.'
              : 'New strategies only record and email signals; you place orders yourself.'
          }
        >
          <Segmented
            size="sm"
            label="Place orders automatically"
            value={autoTrading ? 'on' : 'off'}
            onChange={(v) => setAutoTrading(v === 'on')}
            options={[
              { value: 'off', label: 'No' },
              { value: 'on', label: 'Yes' },
            ]}
          />
        </Field>
        <div className="form-grid form-grid--3">
          <Field label="Order size" htmlFor="pref-amount">
            <div className="input-unit">
              <input
                id="pref-amount"
                type="number"
                min="0"
                step="any"
                value={tradeAmount}
                onChange={(e) => setTradeAmount(e.target.value)}
              />
              <span className="input-unit__text">{usePercent ? '%' : 'USD'}</span>
            </div>
          </Field>
          <Field label="Size in">
            <Segmented
              size="sm"
              label="Size in"
              value={usePercent ? 'percent' : 'dollars'}
              onChange={(v) => setUsePercent(v === 'percent')}
              options={[
                { value: 'dollars', label: 'Dollars' },
                { value: 'percent', label: '% of balance' },
              ]}
            />
          </Field>
        </div>
        <div className="form-grid">
          <Field label="Stop loss" htmlFor="pref-sl" hint="Sell if the price falls this far below the entry.">
            <input id="pref-sl" type="number" min="0" step="any" placeholder="Off" value={stopLoss} onChange={(e) => setStopLoss(e.target.value)} />
          </Field>
          <Field label="Take profit" htmlFor="pref-tp" hint="Sell once the price rises this far above the entry.">
            <input id="pref-tp" type="number" min="0" step="any" placeholder="Off" value={takeProfit} onChange={(e) => setTakeProfit(e.target.value)} />
          </Field>
        </div>
      </div>
      <div className="settings-actions">
        <button type="submit" className="btn btn--primary" disabled={updatingTradingPrefs}>
          {updatingTradingPrefs ? 'Saving…' : 'Save defaults'}
        </button>
      </div>
    </Card>
  );
};

export default TradingPreferencesCard;

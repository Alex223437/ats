import { useMemo, useState } from 'react';
import toast from 'react-hot-toast';
import { placeOrder } from '@/services/tradeService';
import { reasonOf } from '@/utils/errors';
import { isTicker, suggestTickers, tickerName } from '@/utils/tickers';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Segmented from '@/components/ui/Segmented';
import './TradeForm.scss';

const ORDER_TYPES = {
  market: { label: 'Market', help: 'Fills right away at the best price available.' },
  limit: { label: 'Limit', help: 'Fills only at your limit price or better, maybe not at all.' },
  stop: {
    label: 'Stop',
    help: 'Waits until the price reaches the stop price, then fills at market.',
  },
  stop_limit: {
    label: 'Stop limit',
    help: 'Waits until the price reaches the stop price, then becomes a limit order.',
  },
  trailing_stop: {
    label: 'Trailing stop',
    help: 'A stop that follows the price at a fixed distance in dollars or percent.',
  },
};

const TIME_IN_FORCE = [
  { value: 'day', label: 'Today' },
  { value: 'gtc', label: 'Until canceled' },
];

/** The order ticket: what to trade, how much, at which price, and a sentence that says it back. */
const TradeForm = ({ paper, onOrderPlaced }) => {
  const [side, setSide] = useState('buy');
  const [symbol, setSymbol] = useState('');
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [orderType, setOrderType] = useState('market');
  const [sizeBy, setSizeBy] = useState('shares');
  const [qty, setQty] = useState('1');
  const [notional, setNotional] = useState('');
  const [timeInForce, setTimeInForce] = useState('day');
  const [limitPrice, setLimitPrice] = useState('');
  const [stopPrice, setStopPrice] = useState('');
  const [trailPrice, setTrailPrice] = useState('');
  const [trailPercent, setTrailPercent] = useState('');
  const [loading, setLoading] = useState(false);

  const ticker = symbol.trim().toUpperCase();
  const suggestions = useMemo(
    () => (showSuggestions ? suggestTickers(ticker) : []),
    [ticker, showSuggestions]
  );

  // Dollar amounts are only possible for market orders valid for the day.
  const chooseSizeBy = (value) => {
    setSizeBy(value);
    if (value === 'dollars') {
      setOrderType('market');
      setTimeInForce('day');
    }
  };

  const needsLimit = orderType === 'limit' || orderType === 'stop_limit';
  const needsStop = orderType === 'stop' || orderType === 'stop_limit';

  const summary = () => {
    if (!ticker) return 'Pick a ticker to see the order.';
    const amount =
      sizeBy === 'dollars'
        ? `$${notional || 0} of`
        : `${qty || 0} ${Number(qty) === 1 ? 'share' : 'shares'} of`;
    const price = {
      market: 'at market',
      limit: `at $${limitPrice || '—'} or better`,
      stop: `at market once it reaches $${stopPrice || '—'}`,
      stop_limit: `at $${limitPrice || '—'} once it reaches $${stopPrice || '—'}`,
      trailing_stop: trailPercent
        ? `with a ${trailPercent}% trailing stop`
        : `with a $${trailPrice || '—'} trailing stop`,
    }[orderType];
    const until = timeInForce === 'day' ? 'valid today' : 'valid until canceled';
    return `${side === 'buy' ? 'Buy' : 'Sell'} ${amount} ${ticker} ${price}, ${until}.`;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!ticker) return toast.error('Enter a ticker');
    if (!isTicker(ticker))
      return toast.error(`No ticker ${ticker} in the list of US stocks and ETFs`);

    const order = { symbol: ticker, side, order_type: orderType, time_in_force: timeInForce };
    if (sizeBy === 'dollars') {
      if (!(Number(notional) > 0)) return toast.error('Enter the amount in dollars');
      order.notional = parseFloat(notional);
    } else {
      if (!(Number(qty) > 0)) return toast.error('Enter the number of shares');
      order.qty = Number(qty);
    }
    if (needsLimit) order.limit_price = parseFloat(limitPrice) || null;
    if (needsStop) order.stop_price = parseFloat(stopPrice) || null;
    if (orderType === 'trailing_stop') {
      if (trailPrice) order.trail_price = parseFloat(trailPrice);
      if (trailPercent) order.trail_percent = parseFloat(trailPercent);
    }

    try {
      setLoading(true);
      await placeOrder(order);
      toast.success(`${side === 'buy' ? 'Buy' : 'Sell'} order for ${ticker} sent`);
      setSymbol('');
      setLimitPrice('');
      setStopPrice('');
      setTrailPrice('');
      setTrailPercent('');
      setQty('1');
      setNotional('');
      onOrderPlaced?.();
    } catch (err) {
      toast.error(reasonOf(err, 'The order was not placed, try again'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card as="form" className="ticket side-form" title="New order" onSubmit={handleSubmit}>
      <div className="side-form__fields">
        <Segmented
          block
          label="Side"
          value={side}
          onChange={setSide}
          options={[
            { value: 'buy', label: 'Buy', tone: 'positive' },
            { value: 'sell', label: 'Sell', tone: 'negative' },
          ]}
        />

        <Field label="Ticker" htmlFor="ticket-symbol" help={tickerName(ticker)}>
          <div className="ticket__symbol">
            <input
              id="ticket-symbol"
              type="text"
              value={symbol}
              onChange={(e) => {
                setSymbol(e.target.value.toUpperCase());
                setShowSuggestions(true);
              }}
              onFocus={() => setShowSuggestions(true)}
              onBlur={() => setTimeout(() => setShowSuggestions(false), 120)}
              placeholder="AAPL or Apple"
              autoComplete="off"
            />
            {suggestions.length > 0 && (
              <ul className="suggestions" role="listbox">
                {suggestions.map((s) => (
                  <li key={s.ticker}>
                    <button
                      type="button"
                      onMouseDown={() => {
                        setSymbol(s.ticker);
                        setShowSuggestions(false);
                      }}
                    >
                      <span className="ticker">{s.ticker}</span>
                      <span className="suggestions__name">{s.name}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Field>

        <Field label="Amount" htmlFor="ticket-amount">
          <div className="amount amount--tight">
            {sizeBy === 'shares' ? (
              <input
                id="ticket-amount"
                type="number"
                min="0"
                step="any"
                value={qty}
                onChange={(e) => setQty(e.target.value)}
              />
            ) : (
              <input
                id="ticket-amount"
                type="number"
                min="1"
                step="0.01"
                placeholder="500.00"
                value={notional}
                onChange={(e) => setNotional(e.target.value)}
              />
            )}
            <select
              aria-label="Amount in"
              value={sizeBy}
              onChange={(e) => chooseSizeBy(e.target.value)}
            >
              <option value="shares">Shares</option>
              <option value="dollars">Dollars</option>
            </select>
          </div>
        </Field>

        <Field
          label="Order type"
          htmlFor="ticket-type"
          help={
            sizeBy === 'dollars'
              ? 'Dollar amounts trade at market, valid today.'
              : ORDER_TYPES[orderType].help
          }
        >
          <select
            id="ticket-type"
            value={orderType}
            onChange={(e) => setOrderType(e.target.value)}
            disabled={sizeBy === 'dollars'}
          >
            {Object.entries(ORDER_TYPES).map(([value, { label }]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </Field>

        {(needsStop || needsLimit) && (
          <div className="ticket__row">
            {needsStop && (
              <Field label="Stop price" htmlFor="ticket-stop">
                <input
                  id="ticket-stop"
                  type="number"
                  step="0.01"
                  value={stopPrice}
                  onChange={(e) => setStopPrice(e.target.value)}
                />
              </Field>
            )}
            {needsLimit && (
              <Field label="Limit price" htmlFor="ticket-limit">
                <input
                  id="ticket-limit"
                  type="number"
                  step="0.01"
                  value={limitPrice}
                  onChange={(e) => setLimitPrice(e.target.value)}
                />
              </Field>
            )}
          </div>
        )}

        {orderType === 'trailing_stop' && (
          <div className="ticket__row">
            <Field label="Trail in $" htmlFor="ticket-trail">
              <input
                id="ticket-trail"
                type="number"
                step="0.01"
                value={trailPrice}
                onChange={(e) => setTrailPrice(e.target.value)}
              />
            </Field>
            <Field label="or in %" htmlFor="ticket-trail-pct">
              <input
                id="ticket-trail-pct"
                type="number"
                step="0.1"
                value={trailPercent}
                onChange={(e) => setTrailPercent(e.target.value)}
              />
            </Field>
          </div>
        )}

        <Field label="Valid">
          <Segmented
            block
            label="Valid"
            value={timeInForce}
            onChange={setTimeInForce}
            options={TIME_IN_FORCE.map((o) => ({ ...o, disabled: sizeBy === 'dollars' }))}
            disabled={sizeBy === 'dollars'}
          />
        </Field>
      </div>

      <p className="ticket__summary">{summary()}</p>

      <button className="btn btn--primary btn--block" type="submit" disabled={loading}>
        {loading ? 'Sending…' : `${side === 'buy' ? 'Buy' : 'Sell'}${ticker ? ` ${ticker}` : ''}`}
      </button>
      <p className="side-form__note">
        {paper
          ? 'Paper account: orders use virtual money.'
          : 'Live account: orders use real money.'}
      </p>
    </Card>
  );
};

export default TradeForm;

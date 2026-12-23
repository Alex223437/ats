import Field from '@/components/ui/Field';

const UNITS = { shares: 'Shares', dollars: 'Dollars', percent: '% of balance' };

/** Whole shares are the only size with a stop loss, a take profit and short selling. */
export const isWholeShares = (sizeBy, amount) =>
  sizeBy === 'shares' && amount > 0 && Number.isInteger(Number(amount));

/** How much one order buys: a number and what it counts. */
const OrderSize = ({
  id,
  amount,
  onAmount,
  sizeBy,
  onSizeBy,
  units = ['shares', 'dollars', 'percent'],
  disabled,
}) => (
  <Field label="Size of each purchase" htmlFor={id} className="form-grid__wide">
    <div className="amount">
      <input
        id={id}
        type="number"
        min="0"
        step="any"
        disabled={disabled}
        value={amount ?? ''}
        onChange={(e) => onAmount(e.target.value === '' ? '' : Number(e.target.value))}
      />
      <select
        aria-label="Size in"
        disabled={disabled}
        value={sizeBy}
        onChange={(e) => onSizeBy(e.target.value)}
      >
        {units.map((unit) => (
          <option key={unit} value={unit}>
            {UNITS[unit]}
          </option>
        ))}
      </select>
    </div>
  </Field>
);

/** Without it a sell signal only sells what the strategy bought. */
export const ShortSelling = ({ checked, onChange, disabled }) => (
  <label className="check">
    <input
      type="checkbox"
      checked={checked}
      onChange={(e) => onChange(e.target.checked)}
      disabled={disabled}
    />
    Bet on falls too (short selling)
  </label>
);

export default OrderSize;

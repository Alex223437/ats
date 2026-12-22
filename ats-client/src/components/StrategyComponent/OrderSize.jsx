import Field from '@/components/ui/Field';

const UNITS = { shares: 'Shares', dollars: 'Dollars', percent: '% of balance' };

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
  <Field label="Size of each order" htmlFor={id} className="form-grid__wide">
    <div className="amount">
      <input
        id={id}
        type="number"
        min="0"
        step="any"
        disabled={disabled}
        value={amount ?? ''}
        onChange={(e) => onAmount(Number(e.target.value))}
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

export default OrderSize;

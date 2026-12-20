import './ui.scss';

/** A choice between a few options, all visible at once. */
const Segmented = ({ options, value, onChange, disabled = false, label, size = 'md', block = false }) => (
  <div
    role="radiogroup"
    aria-label={label}
    className={`segmented segmented--${size}${block ? ' segmented--block' : ''}`}
  >
    {options.map((option) => {
      const item = typeof option === 'object' ? option : { value: option, label: option };
      const selected = item.value === value;
      return (
        <button
          key={String(item.value)}
          type="button"
          role="radio"
          aria-checked={selected}
          disabled={disabled}
          className={`segmented__item${selected ? ' is-selected' : ''}${item.tone ? ` tone-${item.tone}` : ''}`}
          onClick={() => onChange(item.value)}
        >
          {item.icon}
          {item.label}
        </button>
      );
    })}
  </div>
);

export default Segmented;

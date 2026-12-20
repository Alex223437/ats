import { useId, useRef, useState } from 'react';
import { CircleHelp } from 'lucide-react';
import './ui.scss';

const BUBBLE_WIDTH = 296;

/** A small question mark that explains a term on hover or keyboard focus. */
const Hint = ({ children }) => {
  const id = useId();
  const ref = useRef(null);
  const [open, setOpen] = useState(false);
  const [alignEnd, setAlignEnd] = useState(false);

  const show = () => {
    const rect = ref.current?.getBoundingClientRect();
    setAlignEnd(Boolean(rect && window.innerWidth - rect.left < BUBBLE_WIDTH + 16));
    setOpen(true);
  };
  const hide = () => setOpen(false);

  return (
    <span
      ref={ref}
      className={`hint${alignEnd ? ' hint--end' : ''}${open ? ' is-open' : ''}`}
      onMouseEnter={show}
      onMouseLeave={hide}
      onFocus={show}
      onBlur={hide}
    >
      <button
        type="button"
        className="hint__button"
        aria-describedby={id}
        aria-label="Explain"
        onKeyDown={(e) => e.key === 'Escape' && hide()}
      >
        <CircleHelp aria-hidden="true" />
      </button>
      <span role="tooltip" id={id} className="hint__bubble">
        {children}
      </span>
    </span>
  );
};

export default Hint;

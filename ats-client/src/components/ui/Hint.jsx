import { useEffect, useId, useRef, useState } from 'react';
import { CircleHelp } from 'lucide-react';
import './ui.scss';

const BUBBLE_WIDTH = 296;

/**
 * A small question mark that explains a term on hover or keyboard focus. The bubble is
 * placed against the window, so a scrolling table or a card does not cut it off.
 */
const Hint = ({ children }) => {
  const id = useId();
  const ref = useRef(null);
  const [place, setPlace] = useState(null);

  const show = () => {
    const rect = ref.current.getBoundingClientRect();
    const left = Math.min(rect.left - 8, document.documentElement.clientWidth - BUBBLE_WIDTH);
    setPlace({ left: Math.max(8, left), bottom: window.innerHeight - rect.top + 8 });
  };
  const hide = () => setPlace(null);

  useEffect(() => {
    if (!place) return undefined;
    window.addEventListener('scroll', hide, { capture: true, passive: true });
    return () => window.removeEventListener('scroll', hide, { capture: true });
  }, [place]);

  return (
    <span
      ref={ref}
      className={`hint${place ? ' is-open' : ''}`}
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
      <span role="tooltip" id={id} className="hint__bubble" style={place || undefined}>
        {children}
      </span>
    </span>
  );
};

export default Hint;

import './ui.scss';

/** A state as a small dot and a word: tone is positive, negative, accent or neutral. */
const StatusDot = ({ tone = 'neutral', children }) => (
  <span className={`status status--${tone}`}>
    <span className="status__dot" aria-hidden="true" />
    {children}
  </span>
);

export default StatusDot;

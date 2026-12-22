import './ui.scss';

/**
 * What is missing, why it matters and what to do about it, with one of the hand-drawn
 * doodles of the project. `compact` for a card next to others.
 */
const EmptyState = ({ doodle: Doodle, title, children, action, compact = false }) => (
  <div className={`empty${compact ? ' empty--compact' : ''}`}>
    {Doodle && (
      <div className="empty__figure" aria-hidden="true">
        <Doodle className="doodle empty__doodle" />
      </div>
    )}
    <div className="empty__body">
      <p className="empty__title">{title}</p>
      {children && <p className="empty__text">{children}</p>}
      {action && <div className="empty__action">{action}</div>}
    </div>
  </div>
);

export default EmptyState;

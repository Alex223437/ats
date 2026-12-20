import Hint from './Hint';
import './ui.scss';

/** A surface with an optional title row: title, hint, subtitle and actions on the right. */
const Card = ({
  title,
  subtitle,
  hint,
  actions,
  className = '',
  children,
  as: Tag = 'section',
  ...rest
}) => (
  <Tag className={`card ${className}`} {...rest}>
    {(title || actions) && (
      <div className="card__header">
        <div>
          {title && (
            <h2 className="card__title">
              {title}
              {hint && <Hint>{hint}</Hint>}
            </h2>
          )}
          {subtitle && <p className="card__subtitle">{subtitle}</p>}
        </div>
        {actions && <div className="card__actions">{actions}</div>}
      </div>
    )}
    {children}
  </Tag>
);

export default Card;

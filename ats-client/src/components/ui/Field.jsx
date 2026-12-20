import Hint from './Hint';
import './ui.scss';

/** A label, the control, and an optional line of help below it. */
const Field = ({ label, hint, help, htmlFor, children, className = '' }) => (
  <div className={`field ${className}`}>
    {label && (
      <label className="field__label" htmlFor={htmlFor}>
        {label}
        {hint && <Hint>{hint}</Hint>}
      </label>
    )}
    {children}
    {help && <p className="field__help">{help}</p>}
  </div>
);

export default Field;

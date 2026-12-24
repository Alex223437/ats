import { t } from '@/i18n';
import './LoaderSpinner.scss';

/** A quiet loading indicator; `label` is read by screen readers and shown when `showLabel`. */
const LoaderSpinner = ({ size = 20, label = t('Loading'), showLabel = false }) => (
  <span className="spinner" role="status">
    <span className="spinner__ring" style={{ width: size, height: size }} aria-hidden="true" />
    <span className={showLabel ? 'spinner__label' : 'visually-hidden'}>{label}</span>
  </span>
);

export default LoaderSpinner;

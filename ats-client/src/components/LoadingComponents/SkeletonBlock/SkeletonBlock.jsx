import { t } from '@/i18n';
import './SkeletonBlock.scss';

const SkeletonBlock = ({ rows = 5 }) => (
  <div className="skeleton" aria-busy="true" aria-label={t('Loading')}>
    {[...Array(rows)].map((_, i) => (
      <div key={i} className="skeleton__row" />
    ))}
  </div>
);

export default SkeletonBlock;

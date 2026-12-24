import { t } from '@/i18n';
import './ui.scss';

const MARKS = {
  buy: { label: t('Buy'), shape: 'M4 1 7.5 7h-7z' },
  sell: { label: t('Sell'), shape: 'M4 7 .5 1h7z' },
  hold: { label: t('Hold'), shape: 'M1 3.25h6v1.5H1z' },
};

/** Direction of a signal or an order side: a triangle and a word, the same in every table. */
const SignalMark = ({ action }) => {
  const key = String(action || '').toLowerCase();
  const mark = MARKS[key];
  if (!mark) return <span className="muted">—</span>;
  return (
    <span className={`signal signal--${key}`}>
      <svg width="8" height="8" viewBox="0 0 8 8" aria-hidden="true">
        <path d={mark.shape} fill="currentColor" />
      </svg>
      {mark.label}
    </span>
  );
};

export default SignalMark;

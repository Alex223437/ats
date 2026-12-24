import { number } from '@/utils/format';
import { VERDICTS, verdictOf } from './verdictText';
import { t } from '@/i18n';
import './ui.scss';

const signed = (value) => (value > 0 ? `+${number(value)}` : number(value));

/** The verdict against buy and hold and the range of the gap it rests on. */
const Verdict = ({ strategy }) => {
  const kind = verdictOf(strategy);
  if (!kind) return <span className="muted">—</span>;
  const [low, high] = strategy.comparison.difference_interval;
  return (
    <span className="verdict">
      <span className={VERDICTS[kind].tone}>{VERDICTS[kind].label}</span>
      <span className="muted tnum">
        {t('{low} to {high}', { low: signed(low), high: signed(high) })}
      </span>
    </span>
  );
};

export default Verdict;

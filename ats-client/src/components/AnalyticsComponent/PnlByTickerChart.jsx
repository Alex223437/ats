import { useState } from 'react';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import Segmented from '@/components/ui/Segmented';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import ArrowIcon from '@/assets/svg/arrow1.svg?react';
import { signedMoney, tone } from '@/utils/format';
import { t } from '@/i18n';

/** Result per ticker or per strategy as a ranked list with thin bars. */
export default function PnLByTickerChart({ byTicker = [], byStrategy = [], loading = false }) {
  const [view, setView] = useState('ticker');
  const rows = view === 'ticker' ? byTicker : byStrategy;
  const max = Math.max(...rows.map((r) => Math.abs(r.pnl)), 0) || 1;

  return (
    <Card
      className="ranking-card"
      title={t('Result by')}
      actions={
        <Segmented
          size="sm"
          label={t('Group by')}
          value={view}
          onChange={setView}
          options={[
            { value: 'ticker', label: t('Ticker') },
            { value: 'strategy', label: t('Strategy') },
          ]}
        />
      }
    >
      {loading ? (
        <SkeletonBlock rows={5} />
      ) : rows.length === 0 ? (
        <EmptyState doodle={ArrowIcon} title={t('Nothing to rank yet')} compact>
          {view === 'ticker'
            ? t('Results per ticker appear after the first closed trades.')
            : t('Results per strategy appear after the first closed trades.')}
        </EmptyState>
      ) : (
        <div className="ranking-card__body">
          <ol className="ranking">
            {rows.map((row) => (
              <li key={row.key} className="ranking__row">
                <span className={view === 'ticker' ? 'ticker' : 'ranking__name'} title={row.name}>
                  {row.name}
                </span>
                <span className={`num ${tone(row.pnl)}`}>{signedMoney(row.pnl)}</span>
                <span className="ranking__track" aria-hidden="true">
                  <span
                    className={`ranking__bar ${row.pnl >= 0 ? 'is-up' : 'is-down'}`}
                    style={{ width: `${(Math.abs(row.pnl) / max) * 100}%` }}
                  />
                </span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </Card>
  );
}

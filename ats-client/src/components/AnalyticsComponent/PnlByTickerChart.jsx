import { useState } from 'react';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import Segmented from '@/components/ui/Segmented';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import ArrowIcon from '@/assets/svg/arrow1.svg?react';
import { percent, tone } from '@/utils/format';

/** Result per ticker or per strategy as a ranked list with thin bars. */
export default function PnLByTickerChart({ data = [], byStrategy = [], loading = false }) {
  const [view, setView] = useState('ticker');
  const rows = (
    view === 'ticker'
      ? (data || []).map((d) => ({ key: d.symbol, name: d.symbol, pnl: d.pnl, ticker: true }))
      : (byStrategy || []).map((d) => ({ key: d.strategy_id, name: d.title, pnl: d.pnl }))
  ).sort((a, b) => b.pnl - a.pnl);
  const max = Math.max(...rows.map((r) => Math.abs(r.pnl)), 0) || 1;

  return (
    <Card
      className="ranking-card"
      title="Result by"
      actions={
        <Segmented
          size="sm"
          label="Group by"
          value={view}
          onChange={setView}
          options={[
            { value: 'ticker', label: 'Ticker' },
            { value: 'strategy', label: 'Strategy' },
          ]}
        />
      }
    >
      {loading ? (
        <SkeletonBlock rows={5} />
      ) : rows.length === 0 ? (
        <EmptyState doodle={ArrowIcon} title="Nothing to rank yet" compact>
          Results per {view} appear after the first closed trades.
        </EmptyState>
      ) : (
        <div className="ranking-card__body">
          <ol className="ranking">
            {rows.map((row) => (
              <li key={row.key} className="ranking__row">
                <span className={row.ticker ? 'ticker' : 'ranking__name'} title={row.name}>
                  {row.name}
                </span>
                <span className={`num ${tone(row.pnl)}`}>{percent(row.pnl, { signed: true })}</span>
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

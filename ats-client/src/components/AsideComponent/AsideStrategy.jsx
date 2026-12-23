import { Plus } from 'lucide-react';
import Card from '@/components/ui/Card';
import StatusDot from '@/components/ui/StatusDot';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import './AsideLayout.scss';

const stateOf = (strategy) => {
  if (strategy.last_error) return ['negative', 'Needs attention'];
  return strategy.is_enabled ? ['positive', 'Running'] : ['neutral', 'Stopped'];
};

/** All strategies with their state; the selected one opens in the editor. */
const StrategySidebar = ({ strategies = [], onSelect, onCreate, selectedStrategy, loading }) => (
  <Card
    className="watchlist strategy-list"
    title="Your strategies"
    actions={
      <button type="button" className="btn btn--secondary btn--sm" onClick={onCreate}>
        <Plus aria-hidden="true" />
        New
      </button>
    }
  >
    {loading ? (
      <SkeletonBlock rows={3} />
    ) : strategies.length === 0 ? (
      <p className="watchlist__empty">None yet. The editor is ready for your first one.</p>
    ) : (
      <ul className="watchlist__list">
        {strategies.map((strategy) => {
          const selected = selectedStrategy?.id === strategy.id;
          const [tone, state] = stateOf(strategy);
          return (
            <li key={strategy.id} className={`watchlist__row${selected ? ' is-selected' : ''}`}>
              <button
                type="button"
                className="strategy-list__item"
                onClick={() => onSelect(strategy)}
                aria-pressed={selected}
              >
                <span className="strategy-list__title">{strategy.title || 'Untitled'}</span>
                <span className="strategy-list__meta">
                  <StatusDot tone={tone}>{state}</StatusDot>
                  {strategy.tickers?.length > 0 && (
                    <span className="strategy-list__tickers">{strategy.tickers.join(', ')}</span>
                  )}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    )}
  </Card>
);

export default StrategySidebar;

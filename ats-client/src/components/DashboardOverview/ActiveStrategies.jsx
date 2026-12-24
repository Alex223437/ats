import { Link } from 'react-router-dom';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import SignalMark from '@/components/ui/SignalMark';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import { shares } from '@/utils/format';
import FlowerIcon from '@/assets/svg/flower.svg?react';
import { fromServer, t } from '@/i18n';

const TITLE = t('Running strategies');
const HINT = t(
  'Each running strategy with each of its tickers, the last signal it gave and the shares it holds.'
);

const ActiveStrategies = ({ strategies = [], loading }) => (
  <Card title={TITLE} hint={HINT}>
    {loading ? (
      <SkeletonBlock rows={3} />
    ) : strategies.length > 0 ? (
      <div className="table-scroll">
        <table className="table">
          <thead>
            <tr>
              <th>{t('Strategy')}</th>
              <th>{t('Ticker')}</th>
              <th>{t('Last signal')}</th>
              <th className="num">{t('Holds')}</th>
            </tr>
          </thead>
          <tbody>
            {strategies.map((s) => (
              <tr key={s.id}>
                <td>
                  {s.error ? (
                    <div className="strategy-cell">
                      {s.title}
                      <p className="strategy-error">{fromServer(s.error)}</p>
                    </div>
                  ) : (
                    s.title
                  )}
                </td>
                <td className="ticker">{s.ticker}</td>
                <td>
                  <SignalMark action={s.last_signal} />
                </td>
                <td className="num">{shares(s.holds)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    ) : (
      <EmptyState
        doodle={FlowerIcon}
        title={t('No strategy is running')}
        compact
        action={
          <Link to="/strategy" className="btn btn--secondary btn--sm">
            {t('Go to strategies')}
          </Link>
        }
      >
        {t('A strategy checks your tickers on a schedule and tells you when to buy or sell.')}
      </EmptyState>
    )}
  </Card>
);

export default ActiveStrategies;

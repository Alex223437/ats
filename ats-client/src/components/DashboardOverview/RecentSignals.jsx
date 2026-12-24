import { useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import SignalMark from '@/components/ui/SignalMark';
import SkeletonBlock from '@/components/LoadingComponents/SkeletonBlock/SkeletonBlock';
import TelephoneIcon from '@/assets/svg/telephone.svg?react';
import { dateTime } from '@/utils/format';
import { t } from '@/i18n';

const PAGE_SIZE = 5;
const TITLE = t('Recent signals');

const RecentSignals = ({ signals = [], loading }) => {
  const [page, setPage] = useState(1);

  if (loading) {
    return (
      <Card title={TITLE}>
        <SkeletonBlock rows={4} />
      </Card>
    );
  }

  const items = Array.isArray(signals) ? signals : [];
  if (items.length === 0) {
    return (
      <Card title={TITLE}>
        <EmptyState doodle={TelephoneIcon} title={t('No signals yet')} compact>
          {t('When the rules of a running strategy are met, its signal shows up here.')}
        </EmptyState>
      </Card>
    );
  }

  const pages = Math.ceil(items.length / PAGE_SIZE);
  const shown = items.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  return (
    <Card
      title={TITLE}
      actions={
        pages > 1 && (
          <div className="pager">
            <span className="pager__text num">{t('{page} of {pages}', { page, pages })}</span>
            <button
              type="button"
              className="icon-btn"
              onClick={() => setPage((p) => p - 1)}
              disabled={page === 1}
              aria-label={t('Newer signals')}
            >
              <ChevronLeft aria-hidden="true" />
            </button>
            <button
              type="button"
              className="icon-btn"
              onClick={() => setPage((p) => p + 1)}
              disabled={page === pages}
              aria-label={t('Older signals')}
            >
              <ChevronRight aria-hidden="true" />
            </button>
          </div>
        )
      }
    >
      <div className="table-scroll">
        <table className="table">
          <thead>
            <tr>
              <th>{t('Time')}</th>
              <th>{t('Ticker')}</th>
              <th>{t('Signal')}</th>
              <th>{t('Strategy')}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((signal, index) => (
              <tr key={`${signal.created_at}-${signal.ticker}-${index}`}>
                <td className="secondary tnum">{dateTime(signal.created_at)}</td>
                <td className="ticker">{signal.ticker || '—'}</td>
                <td>
                  <SignalMark action={signal.action} />
                </td>
                <td className="secondary">{signal.strategy_title || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
};

export default RecentSignals;

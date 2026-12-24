import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import api from '@/services/apiService';
import AsideFiltersAnalytics from '../../components/AsideComponent/AsideFiltersAnalytics';
import KpiCards from '../../components/AnalyticsComponent/KpiCards';
import EquityCurveChart from '../../components/AnalyticsComponent/EquityCurveChart';
import PnLByTickerChart from '../../components/AnalyticsComponent/PnlByTickerChart';
import TradesTable from '../../components/AnalyticsComponent/TradesTable';
import PageHeader from '@/components/ui/PageHeader';
import { t } from '@/i18n';
import './AnalyticsPage.scss';

const AnalyticsPage = () => {
  // Everything at first; the filters narrow it down.
  const [filters, setFilters] = useState({});
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Only the answer to the latest filters counts.
    let current = true;
    setLoading(true);
    api
      .get('/analytics', { params: filters })
      .then(({ data }) => current && setResult(data))
      .catch(() => current && toast.error(t('Could not load the results, try again')))
      .finally(() => current && setLoading(false));
    return () => {
      current = false;
    };
  }, [filters]);

  const filtered = Object.values(filters).some(Boolean);

  return (
    <div className="page">
      <PageHeader
        title={t('Analytics')}
        description={t(
          'What your strategies earned, as a whole or for one strategy, ticker or period.'
        )}
      />
      <div className="analytics">
        <AsideFiltersAnalytics onApply={setFilters} applied={filtered} />
        <KpiCards summary={result?.summary} loading={loading} />
        <div className="analytics__row">
          <EquityCurveChart data={result?.curve} loading={loading} />
          <PnLByTickerChart
            byTicker={result?.by_ticker}
            byStrategy={result?.by_strategy}
            loading={loading}
          />
        </div>
        <TradesTable orders={result?.orders} loading={loading} filtered={filtered} />
      </div>
    </div>
  );
};

export default AnalyticsPage;

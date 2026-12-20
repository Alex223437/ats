import { useState, useEffect } from 'react';
import useAnalyticsData from '../../hooks/useAnalyticsData';
import AsideFiltersAnalytics from '../../components/AsideComponent/AsideFiltersAnalytics';
import KpiCards from '../../components/AnalyticsComponent/KpiCards';
import EquityCurveChart from '../../components/AnalyticsComponent/EquityCurveChart';
import PnLByTickerChart from '../../components/AnalyticsComponent/PnlByTickerChart';
import TradesTable from '../../components/AnalyticsComponent/TradesTable';
import PageHeader from '@/components/ui/PageHeader';
import './AnalyticsPage.scss';

const AnalyticsPage = () => {
  // Everything at first; the filters narrow it down.
  const [filters, setFilters] = useState({});
  const {
    overview,
    strategiesPnl,
    topTickers,
    equityCurve,
    trades,
    fetchOverview,
    fetchStrategiesPnl,
    fetchTopTickers,
    fetchEquityCurve,
    fetchTrades,
  } = useAnalyticsData();

  useEffect(() => {
    const swallow = () => {};
    fetchOverview(filters).catch(swallow);
    fetchStrategiesPnl(filters).catch(swallow);
    fetchTopTickers(filters).catch(swallow);
    fetchEquityCurve(filters).catch(swallow);
    fetchTrades(filters).catch(swallow);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters]);

  return (
    <div className="page">
      <PageHeader
        title="Analytics"
        description="How your strategies and trades have done. Narrow it down by strategy, ticker or period."
      />
      <AsideFiltersAnalytics onApply={setFilters} />
      <div className="analytics">
        <KpiCards data={overview.data} loading={overview.loading} />
        <div className="analytics__row">
          <EquityCurveChart data={equityCurve.data} loading={equityCurve.loading} />
          <PnLByTickerChart
            data={topTickers.data}
            byStrategy={strategiesPnl.data}
            loading={topTickers.loading}
          />
        </div>
        <TradesTable trades={trades.data} loading={trades.loading} />
      </div>
    </div>
  );
};

export default AnalyticsPage;

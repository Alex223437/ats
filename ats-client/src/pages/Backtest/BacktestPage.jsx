import { toast } from 'react-hot-toast';
import AsideBacktest from '../../components/AsideComponent/AsideBacktest';
import KpiCards from '../../components/AnalyticsComponent/KpiCards';
import BacktestEquityChart from '../../components/BacktestComponents/BacktestEquityChart';
import BacktestTradesTable from '../../components/BacktestComponents/BacktestTradesTable';
import PageHeader from '@/components/ui/PageHeader';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import ArrowIcon from '@/assets/svg/arrow.svg?react';
import useBacktestApi from '@/hooks/useBacktestApi';
import { markBacktestDone } from '@/utils/onboarding';
import './BacktestPage.scss';

const BacktestPage = () => {
  const { runBacktest, run } = useBacktestApi();
  const result = run.data;
  const loading = run.loading;

  const handleBacktestRun = async (params) => {
    if (!params?.start_date || !params?.end_date) return;
    const start = new Date(params.start_date);
    const end = new Date(params.end_date);
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return;
    if (start >= end) {
      toast.error('The period has to start before it ends');
      return;
    }
    try {
      await runBacktest({ ...params, start_date: start.toISOString(), end_date: end.toISOString() });
      markBacktestDone();
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'The backtest failed, try another period');
    }
  };

  return (
    <div className="page">
      <PageHeader
        title="Backtest"
        description="Replay a strategy on past prices to see how it would have traded. Nothing is sent to the broker."
      />
      <div className="backtest">
        <AsideBacktest onRun={handleBacktestRun} running={loading} />
        <div className="backtest__results">
          {result || loading ? (
            <>
              <KpiCards data={result?.metrics} loading={loading} />
              <BacktestEquityChart data={result?.equity_curve} loading={loading} />
              <BacktestTradesTable trades={result?.trades} loading={loading} />
            </>
          ) : (
            <Card>
              <EmptyState doodle={ArrowIcon} title="No backtest yet">
                Pick a strategy, a ticker and a period on the left, then run the backtest. The
                result, the equity curve and every trade appear here.
              </EmptyState>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
};

export default BacktestPage;

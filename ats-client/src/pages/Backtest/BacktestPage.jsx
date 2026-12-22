import { toast } from 'react-hot-toast';
import AsideBacktest from '../../components/AsideComponent/AsideBacktest';
import BacktestSummary from '../../components/BacktestComponents/BacktestSummary';
import BacktestEquityChart from '../../components/BacktestComponents/BacktestEquityChart';
import BacktestTradesTable from '../../components/BacktestComponents/BacktestTradesTable';
import PageHeader from '@/components/ui/PageHeader';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import ArrowIcon from '@/assets/svg/arrow.svg?react';
import LoaderSpinner from '@/components/LoadingComponents/LoaderSpinner';
import useBacktestApi from '@/hooks/useBacktestApi';
import { markBacktestDone } from '@/utils/onboarding';
import './BacktestPage.scss';

const BacktestPage = () => {
  const { runBacktest, run } = useBacktestApi();
  const result = run.data;
  const loading = run.loading;

  const handleBacktestRun = async (params) => {
    if (params.start_date >= params.end_date) {
      toast.error('The period has to start before it ends');
      return;
    }
    try {
      await runBacktest(params);
      markBacktestDone();
    } catch (err) {
      const detail = err?.response?.data?.detail;
      toast.error(typeof detail === 'string' ? detail : 'The backtest failed, try another period');
    }
  };

  return (
    <div className="page">
      <PageHeader
        title="Backtest"
        description="Replay strategies on past prices, next to simply holding the stock. Nothing is sent to the broker."
      />
      <div className="backtest">
        <AsideBacktest onRun={handleBacktestRun} running={loading} />
        <div className="backtest__results">
          {loading ? (
            <Card>
              <div className="chart-placeholder">
                <LoaderSpinner label="Replaying the strategies" showLabel />
              </div>
            </Card>
          ) : result ? (
            <>
              <BacktestSummary result={result} />
              <BacktestEquityChart result={result} />
              <BacktestTradesTable strategies={result.strategies} />
            </>
          ) : (
            <Card>
              <EmptyState doodle={ArrowIcon} title="No backtest yet">
                Pick one or more strategies, a ticker and a period, then run the backtest. You will
                see whether they beat simply holding the stock, and every trade they made.
              </EmptyState>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
};

export default BacktestPage;

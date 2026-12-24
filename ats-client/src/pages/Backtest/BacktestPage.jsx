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
import { reasonOf } from '@/utils/errors';
import { markBacktestDone } from '@/utils/onboarding';
import { t } from '@/i18n';
import './BacktestPage.scss';

const BacktestPage = () => {
  const { runBacktest, run } = useBacktestApi();
  const result = run.data;
  const loading = run.loading;

  const handleBacktestRun = async (params) => {
    if (params.start_date >= params.end_date) {
      toast.error(t('The period has to start before it ends'));
      return;
    }
    try {
      await runBacktest(params);
      markBacktestDone();
    } catch (err) {
      toast.error(reasonOf(err, t('The backtest failed, try another period')));
    }
  };

  return (
    <div className="page">
      <PageHeader
        title={t('Backtest')}
        description={t(
          'Replay strategies on past prices, next to simply holding the stock. Nothing is sent to the broker.'
        )}
      />
      <div className="split split--results">
        <AsideBacktest onRun={handleBacktestRun} running={loading} />
        <div className="split__main">
          {loading ? (
            <Card>
              <div className="chart-placeholder">
                <LoaderSpinner label={t('Replaying the strategies')} showLabel />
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
              <EmptyState doodle={ArrowIcon} title={t('No backtest yet')}>
                {t(
                  'Pick one or more strategies, a ticker and a period, then run the backtest. You will see whether they beat simply holding the stock, and every trade they made.'
                )}
              </EmptyState>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
};

export default BacktestPage;

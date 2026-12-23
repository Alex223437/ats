import ActiveStrategies from './ActiveStrategies';
import TickerOverview from './TickerOverview';
import BrokerStatus from './BrokerStatus';
import RecentSignals from './RecentSignals';
import MiniChart from './MiniChart';
import GettingStarted from './GettingStarted';
import useDashboardApi from '@/hooks/useDashboardApi';
import './DashboardOverview.scss';

const DashboardOverview = ({ selectedStock, stocks, loadingStocks, watchlist }) => {
  const {
    loading,
    data: { running, tickerData, brokerInfo, recentSignals, miniChartData },
    setBrokerInfo,
  } = useDashboardApi(selectedStock, stocks);

  return (
    <div className="dashboard">
      <GettingStarted
        ready={!loadingStocks && !loading.broker && !loading.strategies}
        brokerConnected={Boolean(brokerInfo?.account_status)}
        hasTickers={stocks.length > 0}
        hasRunningStrategy={running.length > 0}
      />

      <div className="dashboard__row dashboard__row--rail">
        <div className="dashboard__watchlist">{watchlist}</div>
        <MiniChart ticker={selectedStock} data={miniChartData} loading={loading.chart} />
      </div>

      <div className="dashboard__row dashboard__row--wide-left">
        <TickerOverview
          tickers={tickerData || []}
          watched={stocks.length}
          loading={loading.overview}
        />
        <BrokerStatus broker={brokerInfo} loading={loading.broker} setBrokerInfo={setBrokerInfo} />
      </div>

      <div className="dashboard__row">
        <ActiveStrategies strategies={running} loading={loading.strategies} />
        <RecentSignals signals={recentSignals || []} loading={loading.signals} />
      </div>
    </div>
  );
};

export default DashboardOverview;

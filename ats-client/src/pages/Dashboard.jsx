import { useEffect, useState } from 'react';
import AsideDashboard from '../components/AsideComponent/AsideDashboard';
import DashboardOverview from '../components/DashboardOverview/DashboardOverview';
import PageHeader from '@/components/ui/PageHeader';
import { fetchUserStocks } from '@/services/stockService';

const Dashboard = () => {
  const [stocks, setStocks] = useState([]);
  const [selectedStock, setSelectedStock] = useState('');
  const [loadingStocks, setLoadingStocks] = useState(true);

  useEffect(() => {
    const loadStocks = async () => {
      const userStocks = (await fetchUserStocks()) || [];
      setStocks(userStocks);
      if (userStocks.length > 0) setSelectedStock(userStocks[0]);
      setLoadingStocks(false);
    };
    loadStocks();
  }, []);

  return (
    <div className="page">
      <PageHeader
        title="Dashboard"
        description="Your watchlist, the signals of running strategies and your broker account in one place."
      />
      <DashboardOverview
        selectedStock={selectedStock}
        stocks={stocks}
        loadingStocks={loadingStocks}
        watchlist={
          <AsideDashboard
            stocks={stocks}
            setStocks={setStocks}
            selectedStock={selectedStock}
            setSelectedStock={setSelectedStock}
            loading={loadingStocks}
          />
        }
      />
    </div>
  );
};

export default Dashboard;

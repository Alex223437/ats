import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import AsideDashboard from '../components/AsideComponent/AsideDashboard';
import DashboardOverview from '../components/DashboardOverview/DashboardOverview';
import PageHeader from '@/components/ui/PageHeader';
import { fetchUserStocks } from '@/services/stockService';
import { t } from '@/i18n';

const Dashboard = () => {
  const [stocks, setStocks] = useState([]);
  const [selectedStock, setSelectedStock] = useState('');
  const [loadingStocks, setLoadingStocks] = useState(true);

  useEffect(() => {
    const loadStocks = async () => {
      try {
        const userStocks = await fetchUserStocks();
        setStocks(userStocks);
        if (userStocks.length > 0) setSelectedStock(userStocks[0]);
      } catch {
        toast.error(t('Could not load your watchlist, open the page again'));
      } finally {
        setLoadingStocks(false);
      }
    };
    loadStocks();
  }, []);

  return (
    <div className="page">
      <PageHeader
        title={t('Dashboard')}
        description={t(
          'Your watchlist, the signals of running strategies and your broker account in one place.'
        )}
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

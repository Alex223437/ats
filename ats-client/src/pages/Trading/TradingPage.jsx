import { Link } from 'react-router-dom';
import toast from 'react-hot-toast';
import TradeForm from '@/components/TradesComponent/TradeForm';
import OrdersTable from '@/components/TradesComponent/OrdersTable';
import PositionsTable from '@/components/TradesComponent/PositionsTable';
import PageHeader from '@/components/ui/PageHeader';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import LoaderSpinner from '@/components/LoadingComponents/LoaderSpinner';
import StarIcon from '@/assets/svg/star1.svg?react';
import useTradingApi from '@/hooks/useTradingApi';
import './TradingPage.scss';

const TradingPage = () => {
  const {
    connected,
    brokerError,
    initialLoaded,
    orders,
    positions,
    loadingOrders,
    loadingPositions,
    fetchOrders,
    fetchPositions,
  } = useTradingApi();

  const handleOrderCancel = async (id) => {
    try {
      await fetchOrders({ method: 'delete', url: `/orders/${id}` });
      toast.success('Order canceled');
      await fetchOrders({ method: 'get', url: '/orders' });
    } catch {
      toast.error('Could not cancel the order');
    }
  };

  const handlePositionClose = async (symbol) => {
    try {
      await fetchPositions({ method: 'delete', url: `/trades/${symbol}` });
      toast.success(`${symbol} position closed`);
      await fetchPositions({ method: 'get', url: '/trades' });
    } catch {
      toast.error(`Could not close the ${symbol} position`);
    }
  };

  const header = (
    <PageHeader
      title="Trading"
      description="Place orders on your Alpaca paper account by hand, follow them and close what you hold."
    />
  );

  if (connected === null) {
    return (
      <div className="page">
        {header}
        <div className="loader-wrapper">
          <LoaderSpinner label="Checking the broker connection" showLabel />
        </div>
      </div>
    );
  }

  if (connected === false) {
    return (
      <div className="page">
        {header}
        <Card>
          <EmptyState
            doodle={StarIcon}
            title="Connect your broker to trade"
            action={
              <Link to="/settings" className="btn btn--primary">
                Connect Alpaca
              </Link>
            }
          >
            {brokerError && brokerError !== 'Broker not connected'
              ? brokerError
              : 'Orders go to Alpaca. Add the keys of your Alpaca paper account in settings, it trades with virtual money.'}
          </EmptyState>
        </Card>
      </div>
    );
  }

  return (
    <div className="page">
      {header}
      <div className="trading">
        <TradeForm onOrderPlaced={() => fetchOrders({ method: 'get', url: '/orders' })} />
        <div className="trading__tables">
          <PositionsTable
            positions={positions}
            loading={!initialLoaded || loadingPositions}
            onClose={handlePositionClose}
          />
          <OrdersTable
            orders={orders}
            loading={!initialLoaded || loadingOrders}
            onCancel={handleOrderCancel}
          />
        </div>
      </div>
    </div>
  );
};

export default TradingPage;

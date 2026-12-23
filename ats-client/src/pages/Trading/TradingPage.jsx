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
import { reasonOf } from '@/utils/errors';

const TradingPage = () => {
  const { broker, orders, positions, refresh, cancelOrder, closePosition } = useTradingApi();

  const reload = () => refresh().catch(() => toast.error('Could not reload your orders'));

  const handleOrderCancel = async (id) => {
    try {
      await cancelOrder(id);
      toast.success('Order canceled');
    } catch (err) {
      toast.error(reasonOf(err, 'Could not cancel the order'));
    }
    reload();
  };

  const handlePositionClose = async (symbol) => {
    try {
      await closePosition(symbol);
      toast.success(`Order to close ${symbol} sent`);
    } catch (err) {
      toast.error(reasonOf(err, `Could not close the ${symbol} position`));
    }
    reload();
  };

  const header = (
    <PageHeader
      title="Trading"
      description={
        broker?.connected && !broker.paper
          ? 'Place orders on your live Alpaca account by hand, follow them and close what you hold. They trade real money.'
          : 'Place orders on your Alpaca paper account by hand, follow them and close what you hold.'
      }
    />
  );

  if (!broker) {
    return (
      <div className="page">
        {header}
        <div className="loader-wrapper">
          <LoaderSpinner label="Checking the broker connection" showLabel />
        </div>
      </div>
    );
  }

  if (!broker.connected) {
    return (
      <div className="page">
        {header}
        <Card>
          <EmptyState
            doodle={StarIcon}
            title="Connect your broker to trade"
            action={
              <Link to="/settings" className="btn btn--primary">
                {broker.error ? 'Open settings' : 'Connect Alpaca'}
              </Link>
            }
          >
            {broker.error ||
              'Orders go to Alpaca. Add the keys of your Alpaca paper account in settings, it trades with virtual money.'}
          </EmptyState>
        </Card>
      </div>
    );
  }

  return (
    <div className="page">
      {header}
      <div className="split">
        <TradeForm paper={broker.paper} onOrderPlaced={reload} />
        <div className="split__main">
          <PositionsTable positions={positions} onClose={handlePositionClose} />
          <OrdersTable orders={orders} onCancel={handleOrderCancel} />
        </div>
      </div>
    </div>
  );
};

export default TradingPage;

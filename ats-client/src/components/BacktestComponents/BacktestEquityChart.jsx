import Card from '@/components/ui/Card';
import EquityCurve from '@/components/ui/EquityCurve';
import LoaderSpinner from '@/components/LoadingComponents/LoaderSpinner';

export default function BacktestEquityChart({ data = [], loading = false }) {
  const hasData = Array.isArray(data) && data.length > 0;
  return (
    <Card
      title="Equity curve"
      hint="The running total of the strategy's result in percent, trade after trade. The dashed line is zero."
    >
      {loading ? (
        <div className="chart-placeholder">
          <LoaderSpinner label="Replaying the strategy" showLabel />
        </div>
      ) : hasData ? (
        <EquityCurve data={data} height={320} />
      ) : (
        <p className="chart-placeholder">The strategy made no trade in this period.</p>
      )}
    </Card>
  );
}

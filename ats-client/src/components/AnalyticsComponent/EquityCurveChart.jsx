import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import EquityCurve from '@/components/ui/EquityCurve';
import LoaderSpinner from '@/components/LoadingComponents/LoaderSpinner';
import ArrowIcon from '@/assets/svg/arrow.svg?react';

export default function EquityCurveChart({ data = [], loading = false }) {
  const hasData = Array.isArray(data) && data.length > 0;
  return (
    <Card
      title="Equity curve"
      hint="The running total of your result in percent over the period. The dashed line is zero."
    >
      {loading ? (
        <div className="chart-placeholder">
          <LoaderSpinner label="Loading the curve" showLabel />
        </div>
      ) : hasData ? (
        <EquityCurve data={data} height={320} />
      ) : (
        <EmptyState doodle={ArrowIcon} title="No result yet" compact>
          Once trades close, the curve of your result draws itself here.
        </EmptyState>
      )}
    </Card>
  );
}

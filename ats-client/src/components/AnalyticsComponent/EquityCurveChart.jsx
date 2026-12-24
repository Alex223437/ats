import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import EquityCurve from '@/components/ui/EquityCurve';
import LoaderSpinner from '@/components/LoadingComponents/LoaderSpinner';
import ArrowIcon from '@/assets/svg/arrow.svg?react';
import { t } from '@/i18n';

export default function EquityCurveChart({ data = [], loading = false }) {
  const hasData = Array.isArray(data) && data.length > 0;
  return (
    <Card
      title={t('Profit over time')}
      hint={t('The running total of closed trades in dollars. The dashed line is zero.')}
    >
      {loading ? (
        <div className="chart-placeholder">
          <LoaderSpinner label={t('Loading the curve')} showLabel />
        </div>
      ) : hasData ? (
        <EquityCurve data={data} height={320} />
      ) : (
        <EmptyState doodle={ArrowIcon} title={t('No result yet')} compact>
          {t('Once trades close, the curve of your result draws itself here.')}
        </EmptyState>
      )}
    </Card>
  );
}

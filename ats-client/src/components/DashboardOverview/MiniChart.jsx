import { useState } from 'react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import Segmented from '@/components/ui/Segmented';
import LoaderSpinner from '@/components/LoadingComponents/LoaderSpinner';
import SunIcon from '@/assets/svg/sun.svg?react';
import { money, number, percent, date, shortDate, tone } from '@/utils/format';
import { tickerName } from '@/utils/tickers';
import { axisWidth, chartGrid, ChartTooltip, dateAxis, valueAxis } from '@/components/ui/chart';
import { t } from '@/i18n';
import './DashboardOverview.scss';

const RANGES = [
  { value: 21, label: '1M', words: (end) => t('over 1 month to {end}', { end }) },
  { value: 63, label: '3M', words: (end) => t('over 3 months to {end}', { end }) },
  { value: 126, label: '6M', words: (end) => t('over 6 months to {end}', { end }) },
  { value: 252, label: t('1Y'), words: (end) => t('over 1 year to {end}', { end }) },
];

/** Whole dollars on the axis, cents only for cheap stocks. */
const axisPrice = (max) => (value) => number(value, max < 20 ? 2 : 0);

/** The main chart of the dashboard: closing prices of the selected ticker. */
const MiniChart = ({ data = [], ticker, loading = false }) => {
  const [range, setRange] = useState(63);

  if (!ticker) {
    return (
      <Card className="price-chart" title={t('Price')}>
        <EmptyState doodle={SunIcon} title={t('No ticker picked')}>
          {t('Add one to the watchlist, for example SPY or AAPL, and its price chart opens here.')}
        </EmptyState>
      </Card>
    );
  }

  if (loading || !data.length) {
    return (
      <Card className="price-chart" title={ticker} subtitle={tickerName(ticker)}>
        <div className="chart-placeholder price-chart__placeholder">
          {loading ? (
            <LoaderSpinner label={t('Loading {ticker} prices', { ticker })} showLabel />
          ) : (
            <p>
              {t('No prices for {ticker} right now. Open the page again in a few minutes.', {
                ticker,
              })}
            </p>
          )}
        </div>
      </Card>
    );
  }

  const points = data.slice(-range);
  const first = points[0];
  const last = points[points.length - 1];
  const change = first?.Close ? (last.Close / first.Close - 1) * 100 : null;
  // A ticker listed not long ago has less history than the range asks for.
  const period =
    points.length < range
      ? t('since {date}', { date: date(first.Date) })
      : RANGES.find((r) => r.value === range).words(date(last.Date));
  const max = Math.max(...points.map((p) => p.Close));
  const axisLabel = axisPrice(max);

  return (
    <Card className="price-chart">
      <div className="price-chart__head">
        <div>
          <h2 className="price-chart__ticker">
            <span className="ticker">{ticker}</span>
            <span className="price-chart__name">{tickerName(ticker)}</span>
          </h2>
          <div className="price-chart__now">
            <p className="price-chart__price num">{money(last.Close)}</p>
            {change !== null && (
              <p className="secondary">
                <span className={tone(change)}>{percent(change, { signed: true })}</span> {period}
              </p>
            )}
          </div>
        </div>
        <Segmented
          size="sm"
          label={t('Period')}
          options={RANGES}
          value={range}
          onChange={setRange}
        />
      </div>

      <div className="price-chart__plot">
        <ResponsiveContainer width="100%" height={320}>
          <AreaChart data={points} margin={{ top: 8, right: 0, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id="price-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#f1632e" stopOpacity={0.18} />
                <stop offset="100%" stopColor="#f1632e" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid {...chartGrid} />
            <XAxis dataKey="Date" tickFormatter={shortDate} minTickGap={56} {...dateAxis} />
            <YAxis
              domain={['auto', 'auto']}
              tickFormatter={axisLabel}
              width={axisWidth([axisLabel(max)])}
              {...valueAxis}
            />
            <Tooltip
              cursor={{ stroke: 'rgba(237,237,237,0.2)', strokeWidth: 1 }}
              content={<ChartTooltip format={(v) => money(v)} heading={(p) => date(p.Date)} />}
            />
            <Area
              type="linear"
              dataKey="Close"
              stroke="#f1632e"
              strokeWidth={1.5}
              fill="url(#price-fill)"
              dot={false}
              activeDot={{ r: 4, fill: '#f1632e', stroke: '#19191b', strokeWidth: 2 }}
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
};

export default MiniChart;

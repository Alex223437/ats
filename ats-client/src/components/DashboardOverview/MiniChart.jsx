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
import Segmented from '@/components/ui/Segmented';
import LoaderSpinner from '@/components/LoadingComponents/LoaderSpinner';
import { money, percent, date, shortDate, tone } from '@/utils/format';
import { chartAxis, chartGrid, ChartTooltip } from '@/components/ui/chart';
import './DashboardOverview.scss';

const RANGES = [
  { value: 21, label: '1M', words: 'over 1 month' },
  { value: 63, label: '3M', words: 'over 3 months' },
  { value: 126, label: '6M', words: 'over 6 months' },
  { value: 252, label: '1Y', words: 'over 1 year' },
];

/** The main chart of the dashboard: closing prices of the selected ticker. */
const MiniChart = ({ data = [], ticker, loading = false }) => {
  const [range, setRange] = useState(63);

  if (!ticker) {
    return (
      <Card className="price-chart" title="Price">
        <p className="price-chart__placeholder">Pick a ticker in the watchlist to see its price.</p>
      </Card>
    );
  }

  if (loading) {
    return (
      <Card className="price-chart" title={<span className="ticker">{ticker}</span>}>
        <div className="price-chart__placeholder">
          <LoaderSpinner label={`Loading ${ticker} prices`} showLabel />
        </div>
      </Card>
    );
  }

  if (!data.length) {
    return (
      <Card className="price-chart" title={<span className="ticker">{ticker}</span>}>
        <p className="price-chart__placeholder">No price data for {ticker} yet.</p>
      </Card>
    );
  }

  const points = data.slice(-range);
  const first = points[0];
  const last = points[points.length - 1];
  const change = first?.Close ? (last.Close / first.Close - 1) * 100 : null;
  const words = RANGES.find((r) => r.value === range)?.words;

  return (
    <Card className="price-chart">
      <div className="price-chart__head">
        <div>
          <p className="price-chart__ticker">
            <span className="ticker">{ticker}</span>
            <span className="muted">Close {date(last.Date)}</span>
          </p>
          <p className="price-chart__price num">{money(last.Close)}</p>
          {change !== null && (
            <p className={`price-chart__change num ${tone(change)}`}>
              {percent(change, { signed: true })} <span className="muted">{words}</span>
            </p>
          )}
        </div>
        <Segmented size="sm" label="Period" options={RANGES} value={range} onChange={setRange} />
      </div>

      <div className="price-chart__plot">
        <ResponsiveContainer width="100%" height={300}>
          <AreaChart data={points} margin={{ top: 8, right: 0, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id="price-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#f1632e" stopOpacity={0.18} />
                <stop offset="100%" stopColor="#f1632e" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid {...chartGrid} />
            <XAxis dataKey="Date" tickFormatter={shortDate} minTickGap={48} {...chartAxis} />
            <YAxis
              orientation="right"
              domain={['auto', 'auto']}
              tickFormatter={(v) => v.toFixed(0)}
              width={48}
              {...chartAxis}
            />
            <Tooltip
              cursor={{ stroke: 'rgba(237,237,237,0.2)', strokeWidth: 1 }}
              content={<ChartTooltip format={(v) => money(v)} label={(p) => date(p.Date)} />}
            />
            <Area
              type="linear"
              dataKey="Close"
              stroke="#f1632e"
              strokeWidth={1.5}
              fill="url(#price-fill)"
              dot={false}
              activeDot={{ r: 3, fill: '#f1632e', stroke: '#141415', strokeWidth: 2 }}
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
};

export default MiniChart;

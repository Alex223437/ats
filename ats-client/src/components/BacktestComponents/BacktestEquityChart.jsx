import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import Card from '@/components/ui/Card';
import { chartAxis, chartGrid } from '@/components/ui/chart';
import { date, ratioPercent } from '@/utils/format';
import { BENCHMARK, seriesOf } from './backtestText';

const monthYear = (value) =>
  new Date(value).toLocaleDateString('en-GB', { month: 'short', year: '2-digit' });

const CurveTooltip = ({ active, payload, series }) => {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="chart-tooltip">
      <p className="chart-tooltip__label">{date(point.date)}</p>
      {[...series]
        .sort((a, b) => point[b.key] - point[a.key])
        .map((s) => (
          <p className="bt-tooltip__row" key={s.key}>
            <span>
              <span className="bt-key" style={{ background: s.color }} aria-hidden="true" />
              {s.title}
            </span>
            <span className="num">{ratioPercent(point[s.key], { digits: 1, signed: true })}</span>
          </p>
        ))}
    </div>
  );
};

/** Growth of every strategy and of buy and hold from the same starting day. */
export default function BacktestEquityChart({ result }) {
  const series = seriesOf(result);
  return (
    <Card
      title="Growth"
      hint="How the capital would have grown or shrunk since the first day, in percent. All lines start from the same money on the same day."
    >
      <ul className="bt-legend">
        {series.map((s) => (
          <li key={s.key}>
            <span className="bt-key" style={{ background: s.color }} aria-hidden="true" />
            {s.title}
          </li>
        ))}
      </ul>
      <ResponsiveContainer width="100%" height={320}>
        <LineChart data={result.curve} margin={{ top: 8, right: 0, bottom: 0, left: 0 }}>
          <CartesianGrid {...chartGrid} />
          <XAxis dataKey="date" tickFormatter={monthYear} minTickGap={56} {...chartAxis} />
          <YAxis
            orientation="right"
            width={52}
            tickFormatter={(v) => `${Math.round(v * 100)}%`}
            {...chartAxis}
          />
          <ReferenceLine y={0} stroke="rgba(237,237,237,0.2)" strokeDasharray="3 3" />
          <Tooltip
            cursor={{ stroke: 'rgba(237,237,237,0.2)', strokeWidth: 1 }}
            content={<CurveTooltip series={series} />}
          />
          {[...series].reverse().map((s) => (
            <Line
              key={s.key}
              type="linear"
              dataKey={s.key}
              stroke={s.color}
              strokeWidth={s.key === BENCHMARK ? 1.5 : 2}
              dot={false}
              activeDot={{ r: 4, fill: s.color, stroke: '#19191b', strokeWidth: 2 }}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </Card>
  );
}

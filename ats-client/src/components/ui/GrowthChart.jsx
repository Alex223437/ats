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
import { chartGrid, dateAxis, percentAxis, valueAxis } from './chart';
import { date, ratioPercent } from '@/utils/format';
import './ui.scss';

const monthYear = (value) =>
  new Date(value).toLocaleDateString('en-GB', { month: 'short', year: '2-digit' });

/** The short line in a series' colour, next to its name. */
export const SeriesKey = ({ color }) => (
  <span className="series-key" style={{ background: color }} aria-hidden="true" />
);

const CurveTooltip = ({ active, payload, series }) => {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="chart-tooltip">
      <p className="chart-tooltip__label">{date(point.date)}</p>
      {[...series]
        .sort((a, b) => point[b.key] - point[a.key])
        .map((s) => (
          <p className="chart-tooltip__row" key={s.key}>
            <span>
              <SeriesKey color={s.color} />
              {s.title}
            </span>
            <span className="num">{ratioPercent(point[s.key], { digits: 1, signed: true })}</span>
          </p>
        ))}
    </div>
  );
};

/**
 * Growth of several series from the same starting day. `series` is
 * [{ key, title, color, quiet }] in the order of the legend; `quiet` marks the benchmark.
 */
const GrowthChart = ({ data, series }) => (
  <>
    <ul className="series-legend">
      {series.map((s) => (
        <li key={s.key}>
          <SeriesKey color={s.color} />
          {s.title}
        </li>
      ))}
    </ul>
    <ResponsiveContainer width="100%" height={320}>
      <LineChart data={data} margin={{ top: 8, right: 0, bottom: 0, left: 0 }}>
        <CartesianGrid {...chartGrid} />
        <XAxis dataKey="date" tickFormatter={monthYear} minTickGap={56} {...dateAxis} />
        <YAxis
          {...percentAxis(
            data.flatMap((point) => series.map((s) => point[s.key])),
            100
          )}
          {...valueAxis}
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
            strokeWidth={s.quiet ? 1.5 : 2}
            dot={false}
            activeDot={{ r: 4, fill: s.color, stroke: '#19191b', strokeWidth: 2 }}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  </>
);

export default GrowthChart;

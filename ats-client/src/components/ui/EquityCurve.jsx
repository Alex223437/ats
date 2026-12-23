import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';
import { chartGrid, ChartTooltip, dateAxis, percentAxis, valueAxis } from './chart';
import { date, percent, shortDate } from '@/utils/format';

/** Cumulative result in percent over time, with the zero line for reference. */
const EquityCurve = ({ data, height = 320 }) => (
  <ResponsiveContainer width="100%" height={height}>
    <AreaChart data={data} margin={{ top: 8, right: 0, bottom: 0, left: 0 }}>
      <defs>
        <linearGradient id="equity-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#f1632e" stopOpacity={0.16} />
          <stop offset="100%" stopColor="#f1632e" stopOpacity={0} />
        </linearGradient>
      </defs>
      <CartesianGrid {...chartGrid} />
      <XAxis dataKey="date" tickFormatter={shortDate} minTickGap={48} {...dateAxis} />
      <YAxis {...percentAxis(data.map((p) => p.pnl))} {...valueAxis} />
      <ReferenceLine y={0} stroke="rgba(237,237,237,0.2)" strokeDasharray="3 3" />
      <Tooltip
        cursor={{ stroke: 'rgba(237,237,237,0.2)', strokeWidth: 1 }}
        content={
          <ChartTooltip
            format={(v) => percent(v, { signed: true })}
            heading={(p) => date(p.date)}
          />
        }
      />
      <Area
        type="linear"
        dataKey="pnl"
        stroke="#f1632e"
        strokeWidth={1.5}
        fill="url(#equity-fill)"
        dot={false}
        activeDot={{ r: 3, fill: '#f1632e', stroke: '#141415', strokeWidth: 2 }}
        isAnimationActive={false}
      />
    </AreaChart>
  </ResponsiveContainer>
);

export default EquityCurve;

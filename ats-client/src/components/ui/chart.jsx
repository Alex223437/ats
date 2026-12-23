// Shared look of the charts: a muted grid, muted labels, one tooltip.
import { percent, wholeMoney } from '@/utils/format';

export const chartAxis = {
  axisLine: false,
  tickLine: false,
  tick: { fill: '#9a9aa1', fontSize: 13 },
};

/** Values on the right, each label exactly on its line (the library moves the outer ones). */
export const valueAxis = { ...chartAxis, orientation: 'right', interval: 0 };

/** The dates under a chart, clear of the lowest label of the value axis. */
export const dateAxis = { ...chartAxis, tickMargin: 10, height: 34 };

export const chartGrid = {
  vertical: false,
  stroke: 'rgba(237, 237, 237, 0.06)',
};

/** Width of a value axis for its longest label, so the plot ends close to the labels. */
export const axisWidth = (labels) =>
  12 + 8 * Math.max(...labels.map((text) => String(text).length));

/** A percent axis: as many decimals as the range needs, as wide as its longest label. */
export const percentAxis = (values, toPercent = 1) => {
  const low = Math.min(0, ...values) * toPercent;
  const high = Math.max(0, ...values) * toPercent;
  const digits = high - low < 0.5 ? 2 : high - low < 5 ? 1 : 0;
  const tickFormatter = (v) => percent(v * toPercent, { digits });
  // Ticks are round numbers and can go a little beyond the data.
  const labels = [low * 1.25, high * 1.25].map((v) => percent(v, { digits }));
  return { tickFormatter, width: axisWidth(labels) };
};

/** A dollar axis with the same rules, whole dollars only. */
export const moneyAxis = (values) => {
  const range = [Math.min(0, ...values), Math.max(0, ...values)];
  const labels = range.map((v) => wholeMoney(Math.round(v * 1.25)));
  return { tickFormatter: wholeMoney, width: axisWidth(labels) };
};

/**
 * Tooltip content: a heading made from the point and its formatted value. The library puts
 * its own props over these, `label` among them, so none of ours may have that name.
 */
export const ChartTooltip = ({ active, payload, format = (v) => v, heading }) => {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="chart-tooltip">
      <p className="chart-tooltip__label">{heading(point)}</p>
      <p className="chart-tooltip__value num">{format(payload[0].value, point)}</p>
    </div>
  );
};

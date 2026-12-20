// Shared look of the charts: a muted grid, muted mono labels, one tooltip.

export const chartAxis = {
  axisLine: false,
  tickLine: false,
  tick: { fill: '#85858b', fontSize: 11, fontFamily: "'IBM Plex Mono', monospace" },
};

export const chartGrid = {
  vertical: false,
  stroke: 'rgba(237, 237, 237, 0.06)',
};

/** Tooltip content: the point's label and its formatted value. */
export const ChartTooltip = ({ active, payload, format = (v) => v, label }) => {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="chart-tooltip">
      <p className="chart-tooltip__label">{label ? label(point) : ''}</p>
      <p className="chart-tooltip__value num">{format(payload[0].value, point)}</p>
    </div>
  );
};

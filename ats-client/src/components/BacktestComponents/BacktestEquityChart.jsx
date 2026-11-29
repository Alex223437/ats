import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import { format, parseISO } from "date-fns";
import LoaderSpinner from "@/components/LoadingComponents/LoaderSpinner";
import ArrowIcon from '@/assets/svg/arrow.svg?react';
import "./BacktestEquityChart.scss";

export default function BacktestEquityChart({ data = [], loading = false, mode = 'single', titles = [] }) {
  const hasData =
    (mode === 'single' && Array.isArray(data) && data.length > 0) ||
    (mode === 'compare' && Array.isArray(data) && data.length === 2 && data.every((d) => Array.isArray(d) && d.length > 0));

  let chartData = [];
  if (hasData) {
    chartData = mode === 'single' ? data : mergeCompareEquity(data[0], data[1]);
  }

  return (
    <div className="equity-chart-card">
      <h3 className="equity-chart-card__title">Backtest Equity Curve</h3>

      {loading ? (
        <div className="loader-wrapper">
          <LoaderSpinner />
          <p style={{ marginTop: "10px", color: "#94a3b8" }}>
            Loading equity curve...
          </p>
        </div>
      ) : !hasData ? (
        <div className="empty-chart">
          <p>No backtest data available</p>
          <ArrowIcon className="empty-icon" />
        </div>
      ) : mode === 'single' ? (
        <ResponsiveContainer width="100%" height={540}>
          <LineChart data={chartData} margin={{ left: 0 }}>
            <XAxis
              dataKey="date"
              tickFormatter={(str) => format(parseISO(str), "MMM d")}
              tick={{ fill: "#e0e7ff", fontSize: 12 }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              tick={{ fill: "#e0e7ff", fontSize: 12 }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "#1e1b4b",
                border: "1px solid #7c3aed",
                borderRadius: "8px",
                color: "#e0e7ff",
                boxShadow: "0 0 10px rgba(124, 58, 237, 0.4)",
                fontSize: "14px",
              }}
              itemStyle={{ color: "#e0e7ff" }}
              labelStyle={{ color: "#c4b5fd", fontWeight: "bold" }}
            />
            <Legend />
            <Line
              type="monotone"
              dataKey="pnl"
              stroke="#7c3aed"
              strokeWidth={3}
              dot={false}
              name="PnL"
            />
          </LineChart>
        </ResponsiveContainer>
      ) : (
        <ResponsiveContainer width="100%" height={540}>
          <LineChart data={chartData} margin={{ left: 0 }}>
            <XAxis
              dataKey="date"
              tickFormatter={(str) => format(parseISO(str), "MMM d")}
              tick={{ fill: "#e0e7ff", fontSize: 12 }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              tick={{ fill: "#e0e7ff", fontSize: 12 }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "#1e1b4b",
                border: "1px solid #7c3aed",
                borderRadius: "8px",
                color: "#e0e7ff",
                boxShadow: "0 0 10px rgba(124, 58, 237, 0.4)",
                fontSize: "14px",
              }}
              itemStyle={{ color: "#e0e7ff" }}
              labelStyle={{ color: "#c4b5fd", fontWeight: "bold" }}
            />
            <Legend />
            <Line
              type="monotone"
              dataKey="pnlA"
              stroke="#7c3aed"
              strokeWidth={3}
              dot={false}
              name={titles[0] ?? "Strategy A"}
            />
            <Line
              type="monotone"
              dataKey="pnlB"
              stroke="#f97316"
              strokeWidth={3}
              dot={false}
              name={titles[1] ?? "Strategy B"}
            />
          </LineChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}

function mergeCompareEquity(equityA = [], equityB = []) {
  const mapA = Object.fromEntries(equityA.map(d => [d.date, d.pnl]));
  const mapB = Object.fromEntries(equityB.map(d => [d.date, d.pnl]));

  const dates = Array.from(new Set([
    ...Object.keys(mapA),
    ...Object.keys(mapB)
  ])).sort();

  
  let lastA = 0;
  let lastB = 0;

  const merged = dates.map(date => {
    const valueA = mapA.hasOwnProperty(date) ? mapA[date] : lastA;
    const valueB = mapB.hasOwnProperty(date) ? mapB[date] : lastB;

    if (valueA !== undefined) lastA = valueA;
    if (valueB !== undefined) lastB = valueB;

    return {
      date,
      pnlA: valueA ?? null,
      pnlB: valueB ?? null,
    };
  });

  return merged;
}
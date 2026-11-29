import React from "react";
import SkeletonBlock from "@/components/LoadingComponents/SkeletonBlock/SkeletonBlock";
import CircleIcon from "@/assets/svg/circle.svg?react";
import "./BacktestTradesTable.scss";

const Table = ({ title, trades = [] }) => (
  <div className="trades-table__wrapper">
    <h4>{title}</h4>
    <table>
      <thead>
        <tr>
          <th>#</th>
          <th>Action</th>
          <th>Price</th>
          <th>Result</th>
          <th>PnL</th>
          <th>Time</th>
        </tr>
      </thead>
      <tbody>
        {trades.map((trade, index) => (
          <tr key={index}>
            <td>{index + 1}</td>
            <td>
              <span className={`badge ${trade.action === "buy" ? "buy" : "sell"}`}>
                {trade.action.toUpperCase()}
              </span>
            </td>
            <td>{trade.price.toFixed(2)}</td>
            <td>{trade.result.toUpperCase()}</td>
            <td style={{ color: trade.pnl >= 0 ? "#22c55e" : "#ef4444" }}>
              {trade.pnl >= 0 ? "+" : ""}{trade.pnl.toFixed(2)}%
            </td>
            <td>{new Date(trade.time).toLocaleString()}</td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

export default function BacktestTradesTable({ trades = [], mode = 'single', loading = false, titles = [] }) {
  const hasData = mode === 'compare'
    ? Array.isArray(trades) && trades.length === 2 && trades[0]?.length && trades[1]?.length
    : Array.isArray(trades) && trades.length > 0;

  if (loading) {
    return (
      <div className="trades-table">
        <h3 className="trades-table__title">Trades Table</h3>
        <SkeletonBlock rows={5} />
      </div>
    );
  }

  if (!hasData) {
    return (
      <div className="trades-table empty-chart">
        <p>No trades available for selected period.</p>
        <CircleIcon className="empty-icon empty-icon-empty" />
      </div>
    );
  }

  return (
    <div className={`trades-table ${mode === 'compare' ? 'compare-mode' : ''}`}>
      <h3 className="trades-table__title">Trades Table</h3>
      {mode === 'compare' ? (
        <div className="trades-table__compare-grid">
          <Table title={titles[0] ?? "Strategy A"} trades={trades[0]} />
          <Table title={titles[1] ?? "Strategy B"} trades={trades[1]} />
        </div>
      ) : (
        <Table title={titles[0] ?? "Backtest Results"} trades={trades} />
      )}
    </div>
  );
}
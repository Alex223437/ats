import React from "react";
import "./KpiCards.scss";

const KPILabels = [
  "Total PnL",
  "Win Rate",
  "Avg. Pott",
  "Max Drawdown",
  "Sharpe Ratio",
];

const KPIFieldMap = {
  "Total PnL": "total_pnl",
  "Win Rate": "win_rate",
  "Avg. Pott": "average_pnl",
  "Max Drawdown": "max_drawdown",
  "Sharpe Ratio": "sharpe_ratio",
};

const getFormatted = (key, value) => {
  if (value === undefined || value === null) return "—";

  switch (key) {
    case "Total PnL":
      return `${value > 0 ? "+" : ""}${value.toFixed(2)}%`;

    case "Win Rate":
      return `${value.toFixed(0)}%`;

    case "Avg. Pott":
    case "Max Drawdown":
      return value.toFixed(2);

    case "Sharpe Ratio":
      return value.toFixed(2);

    default:
      return value;
  }
};

const KpiCards = ({ data, mode = "single", titles = [] }) => {
  if (mode === "compare" && Array.isArray(data)) {
    return (
      <div className="kpi-cards--compare">
        <div className="kpi-cards__column">
          <div className="kpi-cards__title">{titles[0] ?? "Strategy A"}</div>
          {KPILabels.map((label) => (
            <div className="kpi-card" key={label}>
              <div className="kpi-card__label">{label}</div>
              <div className="kpi-card__value">
                {getFormatted(label, data[0]?.[KPIFieldMap[label]])}
              </div>
            </div>
          ))}
        </div>
        <div className="kpi-cards__column">
          <div className="kpi-cards__title">{titles[1] ?? "Strategy B"}</div>
          {KPILabels.map((label) => (
            <div className="kpi-card" key={label}>
              <div className="kpi-card__label">{label}</div>
              <div className="kpi-card__value">
                {getFormatted(label, data[1]?.[KPIFieldMap[label]])}
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  // Default single mode
  return (
    <div className="kpi-cards">
      {KPILabels.map((label, idx) => {
        const value = data?.[KPIFieldMap[label]];
        return (
          <div className="kpi-card" key={idx}>
            <div className="kpi-card__label">{label}</div>
            <div className={`kpi-card__value ${label === "Max Drawdown" && value < 0 ? "negative" : ""}`}>
              {getFormatted(label, value)}
            </div>
          </div>
        );
      })}
    </div>
  );
};

export default KpiCards;
// Plain-language names and explanations of the advisor's results.

const NAMES = {
  buy_and_hold: 'Buy and hold',
  sma_50_200: 'SMA 50/200 crossover',
  tsmom_252: '12-month momentum',
  rsi_14_30_70: 'RSI 30/70 reversion',
  'logreg walk-forward': 'Logistic regression',
  'gboost walk-forward': 'Gradient boosting',
  'cnn_lstm walk-forward': 'CNN-LSTM network',
  cash: 'Cash',
};

export const strategyName = (name) => NAMES[name] || name;

export const PRESETS = [
  { value: 'conservative', label: 'Careful' },
  { value: 'balanced', label: 'Balanced' },
  { value: 'aggressive', label: 'Bold' },
  { value: 'custom', label: 'Custom' },
];

/** The fields of a preset, in the units of the form (percent, years). */
export const presetFields = (profile) => ({
  maxDrawdown: Math.round(profile.max_drawdown * 100),
  horizon: profile.horizon_years,
  confidence: Math.round(profile.confidence * 100),
  maxVolatility: profile.max_volatility ? Math.round(profile.max_volatility * 100) : '',
});

export const FALLBACK_PRESETS = {
  conservative: { max_drawdown: 0.1, horizon_years: 3, confidence: 0.9, max_volatility: null },
  balanced: { max_drawdown: 0.2, horizon_years: 3, confidence: 0.9, max_volatility: null },
  aggressive: { max_drawdown: 0.35, horizon_years: 5, confidence: 0.8, max_volatility: null },
};

const pct = (value) => `${Math.round(value * 100)}%`;

/** Why the advisor recommends what it does. */
export const reasonText = (recommendation) => {
  const { reason, alternative, edge_over_benchmark: edge } = recommendation;
  switch (reason) {
    case 'best':
      return `It has the best median outcome and ends above buy-and-hold on ${pct(edge)} of the simulated paths.`;
    case 'benchmark_best':
      return 'Buy-and-hold itself has the best median outcome within your limits.';
    case 'no_reliable_edge':
      return `${strategyName(alternative)} does better in the median, but ends above buy-and-hold on only ${pct(edge)} of the simulated paths. That is not reliable enough to take on a model instead of simply holding the market.`;
    case 'nothing_fits':
      return 'No strategy keeps within your drawdown limit, not even with 5% of the capital. Keep the money in cash or accept a larger drawdown.';
    case 'no_gain':
      return 'No strategy gains in the median within your limits, so cash is the better choice.';
    default:
      return '';
  }
};

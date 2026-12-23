// Plain-language names for the strategy settings, shared by the editor and the details.

// Every value is on a fixed scale or in % of the price, so one strategy means the same
// on every ticker (the server's rule engine, services/rule_engine.py, uses the same
// definitions for the backtest and for the live signals). An indicator gives no signal
// until it has enough bars, e.g. 50 for the 50-bar average.
export const INDICATORS = {
  RSI: {
    label: 'RSI',
    help: "Relative strength index over 14 bars (Wilder's), 0 to 100. Below 30 is often read as oversold, above 70 as overbought.",
    unit: '',
    defaults: { buy: { operator: '<', value: 30 }, sell: { operator: '>', value: 70 } },
    sentence: (op, value) => `RSI over 14 bars is ${op} ${value}`,
  },
  MACD: {
    label: 'MACD',
    help: 'MACD histogram: the MACD line minus its 9-bar signal line, in % of the price. Crossing 0 upwards means momentum turns up.',
    unit: '%',
    defaults: { buy: { operator: '>', value: 0 }, sell: { operator: '<', value: 0 } },
    sentence: (op, value) => `the MACD histogram is ${op} ${value}% of the price`,
  },
  SMA: {
    label: 'SMA 10 / 50',
    help: 'Gap between the 10-bar and the 50-bar simple moving average, in % of the 50-bar one. Above 0 the short average is above the long one; crossing 0 upwards is the classic buy signal.',
    unit: '%',
    defaults: { buy: { operator: '>', value: 0 }, sell: { operator: '<', value: 0 } },
    sentence: (op, value) => `the gap between the 10- and 50-bar averages is ${op} ${value}%`,
  },
  'Bollinger Bands': {
    label: 'Bollinger %B',
    help: 'Where the close sits in the 20-bar Bollinger band (two standard deviations around the average): 0 is the lower band, 0.5 the average, 1 the upper band. Below 0 the close is under the lower band.',
    unit: '%B',
    defaults: { buy: { operator: '<', value: 0 }, sell: { operator: '>', value: 1 } },
    sentence: (op, value) =>
      `the close is ${op} ${value} on the band scale (0 lower band, 1 upper band)`,
  },
};

export const OPERATORS = [
  { value: '<', label: 'below' },
  { value: '<=', label: 'at or below' },
  { value: '==', label: 'equal to' },
  { value: '>=', label: 'at or above' },
  { value: '>', label: 'above' },
];

export const operatorWord = (op) => OPERATORS.find((o) => o.value === (op || '>'))?.label || op;

export const ALERTS = 'NotifyOnly';

export const AUTOMATION_MODES = [
  { value: ALERTS, label: 'Tell me' },
  { value: 'FullAuto', label: 'Trade for me' },
];

/** The former modes Manual and SemiAuto never did anything but notify. */
export const modeOf = (strategy) => (strategy.automation_mode === 'FullAuto' ? 'FullAuto' : ALERTS);

export const automationHelp = (mode) =>
  mode === 'FullAuto'
    ? 'Buys on a buy signal and sells what it bought on a sell signal, at market. Orders go to your Alpaca account.'
    : 'Records every signal and, with email alerts on in settings, emails it to you. You place orders yourself.';

export const CHECK_FREQUENCIES = ['1 Minute', '5 Minutes', '15 Minutes', '1 Hour', '1 Day'];

/** 1 Day -> Every day, 5 Minutes -> Every 5 minutes */
export const frequencyLabel = (value) => `Every ${value.toLowerCase().replace(/^1 /, '')}`;

export const TIMEFRAMES = [
  { value: '1Min', label: '1 minute' },
  { value: '5Min', label: '5 minutes' },
  { value: '1H', label: '1 hour' },
  { value: '1D', label: '1 day' },
];

export const timeframeLabel = (value) => TIMEFRAMES.find((t) => t.value === value)?.label || value;

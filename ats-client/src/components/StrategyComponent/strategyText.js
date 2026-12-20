// Plain-language names for the strategy settings, shared by the editor and the details.

export const INDICATORS = {
  RSI: {
    label: 'RSI',
    help: 'Relative strength index over 14 bars, 0 to 100. Below 30 is often read as oversold, above 70 as overbought.',
    needsValue: true,
    sentence: (op, value) => `RSI over 14 bars is ${op} ${value}`,
  },
  MACD: {
    label: 'MACD',
    help: 'Momentum: MACD minus its signal line. Crossing 0 upwards means momentum turns up.',
    needsValue: true,
    sentence: (op, value) => `MACD minus its signal line is ${op} ${value}`,
  },
  SMA: {
    label: 'SMA 10 / 50',
    help: 'Compares the 10-bar simple moving average with the 50-bar one. The short one crossing above the long one is a classic buy signal.',
    needsValue: false,
    sentence: (op) => `the 10-bar average is ${op} the 50-bar average`,
  },
  'Bollinger Bands': {
    label: 'Bollinger Bands',
    help: 'In this version the rule compares the closing price with a price you set; the bands themselves are not used yet.',
    needsValue: true,
    sentence: (op, value) => `the closing price is ${op} $${value}`,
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

export const AUTOMATION_MODES = [
  { value: 'Manual', label: 'Manual' },
  { value: 'NotifyOnly', label: 'Notify only' },
  { value: 'SemiAuto', label: 'Semi-automatic' },
  { value: 'FullAuto', label: 'Fully automatic' },
];

export const automationHelp = (mode) =>
  mode === 'FullAuto'
    ? 'Places an order at Alpaca on every signal, with the order settings above.'
    : 'Records every signal and, with email alerts on in settings, emails it to you. You place orders yourself.';

export const automationLabel = (mode) =>
  AUTOMATION_MODES.find((m) => m.value === mode)?.label || mode || '—';

export const CHECK_FREQUENCIES = ['1 Minute', '5 Minutes', '15 Minutes', '1 Hour', '1 Day'];

export const TIMEFRAMES = [
  { value: '1Min', label: '1 minute' },
  { value: '5Min', label: '5 minutes' },
  { value: '1H', label: '1 hour' },
  { value: '1D', label: '1 day' },
];

export const timeframeLabel = (value) => TIMEFRAMES.find((t) => t.value === value)?.label || value;

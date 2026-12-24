// Plain-language names for the strategy settings, shared by the editor and the details.

import { t } from '@/i18n';

// Every value is on a fixed scale or in % of the price, so one strategy means the same
// on every ticker (the server's rule engine, services/rule_engine.py, uses the same
// definitions for the backtest and for the live signals). An indicator gives no signal
// until it has enough bars, e.g. 50 for the 50-bar average.
export const INDICATORS = {
  RSI: {
    label: 'RSI',
    help: t(
      "Relative strength index over 14 bars (Wilder's), 0 to 100. Below 30 is often read as oversold, above 70 as overbought."
    ),
    unit: '',
    defaults: { buy: { operator: '<', value: 30 }, sell: { operator: '>', value: 70 } },
    sentence: (op, value) => t('RSI over 14 bars is {op} {value}', { op, value }),
  },
  MACD: {
    label: 'MACD',
    help: t(
      'MACD histogram: the MACD line minus its 9-bar signal line, in % of the price. Crossing 0 upwards means momentum turns up.'
    ),
    unit: '%',
    defaults: { buy: { operator: '>', value: 0 }, sell: { operator: '<', value: 0 } },
    sentence: (op, value) => t('the MACD histogram is {op} {value}% of the price', { op, value }),
  },
  SMA: {
    label: 'SMA 10 / 50',
    help: t(
      'Gap between the 10-bar and the 50-bar simple moving average, in % of the 50-bar one. Above 0 the short average is above the long one; crossing 0 upwards is the classic buy signal.'
    ),
    unit: '%',
    defaults: { buy: { operator: '>', value: 0 }, sell: { operator: '<', value: 0 } },
    sentence: (op, value) =>
      t('the gap between the 10- and 50-bar averages is {op} {value}%', { op, value }),
  },
  'Bollinger Bands': {
    label: 'Bollinger %B',
    help: t(
      'Where the close sits in the 20-bar Bollinger band (two standard deviations around the average): 0 is the lower band, 0.5 the average, 1 the upper band. Below 0 the close is under the lower band.'
    ),
    unit: '%B',
    defaults: { buy: { operator: '<', value: 0 }, sell: { operator: '>', value: 1 } },
    sentence: (op, value) =>
      t('the close is {op} {value} on the band scale (0 lower band, 1 upper band)', { op, value }),
  },
};

export const OPERATORS = [
  { value: '<', label: t('below') },
  { value: '<=', label: t('at or below') },
  { value: '==', label: t('equal to') },
  { value: '>=', label: t('at or above') },
  { value: '>', label: t('above') },
];

export const operatorWord = (op) => OPERATORS.find((o) => o.value === (op || '>'))?.label || op;

export const ALERTS = 'NotifyOnly';

export const AUTOMATION_MODES = [
  { value: ALERTS, label: t('Tell me') },
  { value: 'FullAuto', label: t('Trade for me') },
];

/** The former modes Manual and SemiAuto never did anything but notify. */
export const modeOf = (strategy) => (strategy.automation_mode === 'FullAuto' ? 'FullAuto' : ALERTS);

export const automationHelp = (mode) =>
  mode === 'FullAuto'
    ? t(
        'Buys on a buy signal and sells what it bought on a sell signal, at market. Orders go to your Alpaca account.'
      )
    : t(
        'Records every signal and, with email alerts on in settings, emails it to you. You place orders yourself.'
      );

export const CHECK_FREQUENCIES = [
  { value: '1 Minute', label: t('1 minute'), every: t('Every minute') },
  { value: '5 Minutes', label: t('5 minutes'), every: t('Every 5 minutes') },
  { value: '15 Minutes', label: t('15 minutes'), every: t('Every 15 minutes') },
  { value: '1 Hour', label: t('1 hour'), every: t('Every hour') },
  { value: '1 Day', label: t('1 day'), every: t('Every day') },
];

export const frequencyLabel = (value) =>
  CHECK_FREQUENCIES.find((f) => f.value === value)?.every || value;

export const TIMEFRAMES = [
  { value: '1Min', label: t('1 minute') },
  { value: '5Min', label: t('5 minutes') },
  { value: '1H', label: t('1 hour') },
  { value: '1D', label: t('1 day') },
];

export const timeframeLabel = (value) => TIMEFRAMES.find((f) => f.value === value)?.label || value;

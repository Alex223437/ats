// Colours and plain-language readings of the walk-forward evaluation.

import { verdictOf } from '@/components/ui/verdictText';
import { strategyName } from '../Advisor/advisorText';

/** A colour belongs to a strategy; the two groups are checked for colour-blind separation. */
const COLORS = {
  'gboost walk-forward': '#f1632e',
  'logreg walk-forward': '#3987e5',
  'cnn_lstm walk-forward': '#199e70',
  sma_50_200: '#9085e9',
  tsmom_252: '#c98500',
  rsi_14_30_70: '#d55181',
};
const BENCHMARK_COLOR = '#a1a1a6';

export const colorOf = (name) => COLORS[name] || BENCHMARK_COLOR;

export const GROUPS = [
  { value: 'model', label: 'Learned models' },
  { value: 'rule', label: 'Indicator rules' },
];

/** The lines of the growth chart: one group of strategies and buy and hold. */
export const linesOf = (evidence, kind) => [
  ...evidence.strategies
    .filter((s) => s.kind === kind)
    .map((s) => ({ key: s.name, title: strategyName(s.name), color: colorOf(s.name) })),
  {
    key: evidence.benchmark.name,
    title: strategyName(evidence.benchmark.name),
    color: BENCHMARK_COLOR,
    quiet: true,
  },
];

/** Every strategy and buy and hold, the best return for the risk first. */
export const rankedOf = (evidence) =>
  [evidence.benchmark, ...evidence.strategies].sort((a, b) => b.metrics.sharpe - a.metrics.sharpe);

/** In how many years a strategy earned more than buy and hold. */
export const yearsAhead = (strategy, benchmark) =>
  Object.entries(strategy.per_year).filter(([year, value]) => value > benchmark.per_year[year])
    .length;

const list = (names) =>
  names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`;

/** One answer to "does any of this beat simply holding the market?" */
export const answer = (evidence) => {
  const names = (kind) =>
    evidence.strategies.filter((s) => verdictOf(s) === kind).map((s) => strategyName(s.name));
  if (evidence.strategies.every((s) => !s.comparison)) {
    return 'The statistical tests of these results are not ready yet.';
  }
  const better = names('better');
  const worse = names('worse');
  if (better.length) {
    return `${list(better)} earned more for the risk taken than simply holding the market, by more than chance would explain.`;
  }
  const rest = worse.length ? ` ${list(worse)} did clearly worse.` : '';
  return `None of the ${evidence.strategies.length} strategies reliably beats simply holding the market: luck can explain the gaps.${rest}`;
};

/** A probability in percent; the ends are never rounded to certainty. */
export const chance = (p) => {
  if (p > 0.99) return 'more than 99%';
  if (p < 0.01) return 'less than 1%';
  return `${Math.round(p * 100)}%`;
};

const PARAMETERS = {
  C: (v) => `regularisation C ${v}`,
  learning_rate: (v) => `learning rate ${v}`,
  max_depth: (v) => `depth ${v}`,
  max_iter: (v) => `${v} trees`,
  units: (v) => `${v} units`,
  window: (v) => `${v}-day window`,
};

const settings = (choice) => {
  const text = Object.entries(choice.params)
    .map(([name, value]) => (PARAMETERS[name] ? PARAMETERS[name](value) : `${name} ${value}`))
    .join(', ');
  return text.charAt(0).toUpperCase() + text.slice(1);
};

const yearsText = (years) => {
  const parts = [];
  years.forEach((year) => {
    const last = parts.at(-1);
    if (last && last[1] === year - 1) last[1] = year;
    else parts.push([year, year]);
  });
  return parts.map(([from, to]) => (from === to ? `${from}` : `${from}–${to}`)).join(', ');
};

/** The settings a model used, each with the years it was picked for. */
export const pickedSettings = (strategy) => {
  const groups = new Map();
  strategy.choices.forEach((choice) => {
    const row = {
      settings: settings(choice),
      horizon: choice.horizon === 1 ? 'Next day' : `${choice.horizon} days`,
      entry: `${Math.round(choice.entry * 100)}%`,
      shorts: choice.allow_short ? 'Yes' : 'No',
    };
    const key = JSON.stringify(row);
    if (!groups.has(key)) groups.set(key, { ...row, years: [] });
    groups.get(key).years.push(choice.year);
  });
  return [...groups.values()].map((row) => ({ ...row, years: yearsText(row.years) }));
};

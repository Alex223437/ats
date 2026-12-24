// Colours and plain-language readings of the walk-forward evaluation.

import { verdictOf } from '@/components/ui/verdictText';
import { strategyName } from '../Advisor/advisorText';
import { listOf, plural, t } from '@/i18n';
import { plainNumber, ratioPercent } from '@/utils/format';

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
  { value: 'model', label: t('Learned models') },
  { value: 'rule', label: t('Indicator rules') },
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

/** One answer to "does any of this beat simply holding the market?" */
export const answer = (evidence) => {
  const names = (kind) =>
    evidence.strategies.filter((s) => verdictOf(s) === kind).map((s) => strategyName(s.name));
  if (evidence.strategies.every((s) => !s.comparison)) {
    return t('The statistical tests of these results are not ready yet.');
  }
  const better = names('better');
  const worse = names('worse');
  if (better.length) {
    return t(
      '{names} earned more for the risk taken than simply holding the market, by more than chance would explain.',
      { names: listOf(better) }
    );
  }
  const none = t(
    'None of the {count} strategies reliably beats simply holding the market: luck can explain the gaps.',
    { count: evidence.strategies.length }
  );
  return worse.length
    ? `${none} ${t('{names} did clearly worse.', { names: listOf(worse) })}`
    : none;
};

/** A probability in percent; the ends are never rounded to certainty. */
export const chance = (p) => {
  if (p > 0.99) return t('more than 99%');
  if (p < 0.01) return t('less than 1%');
  return ratioPercent(p, { digits: 0 });
};

const PARAMETERS = {
  C: (value) => t('regularisation C {value}', { value }),
  learning_rate: (value) => t('learning rate {value}', { value }),
  max_depth: (value) => t('depth {value}', { value }),
  max_iter: (value) => t('{value} trees', { value }),
  units: (value) => t('{value} units', { value }),
  window: (value) => t('{value}-day window', { value }),
};

const settings = (choice) => {
  const text = Object.entries(choice.params)
    .map(([name, value]) =>
      PARAMETERS[name] ? PARAMETERS[name](plainNumber(value)) : `${name} ${value}`
    )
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
      horizon: choice.horizon === 1 ? t('Next day') : plural(choice.horizon, '{n} day', '{n} days'),
      entry: ratioPercent(choice.entry, { digits: 0 }),
      shorts: choice.allow_short ? t('Yes') : t('No'),
    };
    const key = JSON.stringify(row);
    if (!groups.has(key)) groups.set(key, { ...row, years: [] });
    groups.get(key).years.push(choice.year);
  });
  return [...groups.values()].map((row) => ({ ...row, years: yearsText(row.years) }));
};

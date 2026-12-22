// Series colours and plain-language readings of a backtest.

import { verdictOf } from '@/components/ui/verdictText';

export const BENCHMARK = 'buy_and_hold';
export const MAX_STRATEGIES = 4;

/** Fixed order, checked for colour-blind separation on the dark surface; grey is buy and hold. */
const COLORS = ['#f1632e', '#3987e5', '#199e70', '#9085e9'];
export const BENCHMARK_COLOR = '#a1a1a6';

/** The lines of the chart and the rows of the table, in one order and one colour each. */
export const seriesOf = (result) => [
  ...result.strategies
    .map((s, i) => ({ key: String(s.id), title: s.title, color: COLORS[i], strategy: s }))
    .filter((s) => s.strategy.metrics),
  {
    key: BENCHMARK,
    title: 'Buy and hold',
    color: BENCHMARK_COLOR,
    quiet: true,
    metrics: result.benchmark.metrics,
  },
];

/** One sentence that answers "should I have used this instead of just holding?" */
export const summarize = (result) => {
  const tested = result.strategies.filter((s) => s.metrics);
  if (!tested.length) return 'None of the strategies could be tested in this period.';
  if (!result.test) {
    return 'The period is too short to tell skill from luck. Test at least 60 trading days.';
  }
  const names = (kind) => tested.filter((s) => verdictOf(s) === kind).map((s) => s.title);
  const better = names('better');
  const worse = names('worse');
  const one = tested.length === 1;
  if (better.length) {
    return `${better.join(', ')} earned more for the risk taken than buy and hold, by more than chance would explain.`;
  }
  if (one && worse.length) {
    return `For the risk taken it did clearly worse than simply holding ${result.ticker}.`;
  }
  if (one && !tested[0].comparison)
    return 'The strategy never traded in this period, so there is nothing to compare.';
  if (one)
    return `For the risk taken it is not reliably different from simply holding ${result.ticker}: luck can explain the gap.`;
  const rest = worse.length ? ` ${worse.join(', ')} did clearly worse.` : '';
  return `None of them reliably beats simply holding ${result.ticker}: luck can explain the gap.${rest}`;
};

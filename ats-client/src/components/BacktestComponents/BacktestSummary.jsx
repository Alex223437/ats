import Card from '@/components/ui/Card';
import Hint from '@/components/ui/Hint';
import { date, isNumber, number, percent, ratioPercent, tone } from '@/utils/format';
import { BENCHMARK, seriesOf, summarize, VERDICTS, verdictOf } from './backtestText';

const signed = (value) => (value > 0 ? `+${number(value)}` : number(value));

const HEADERS = [
  ['Return', 'Profit or loss over the whole period, with trading costs and profits reinvested.'],
  ['Per year', 'The same growth as a steady yearly rate.'],
  [
    'Deepest fall',
    'The worst drop from a previous high: the loss you would have had to sit through.',
  ],
  ['Sharpe', 'Return per unit of risk. The fairest single number to compare strategies by.'],
  ['In the market', 'Share of the time with an open position.'],
  ['Trades', 'Finished round trips, a buy and its sell.'],
  ['Win rate', 'Share of trades that ended with a profit.'],
];

const Verdict = ({ strategy }) => {
  const kind = verdictOf(strategy);
  if (!kind) return <span className="muted">—</span>;
  const [low, high] = strategy.comparison.difference_interval;
  return (
    <span className="bt-verdict">
      <span className={VERDICTS[kind].tone}>{VERDICTS[kind].label}</span>
      <span className="muted tnum">
        {signed(low)} to {signed(high)}
      </span>
    </span>
  );
};

/** The answer in words, then every strategy next to buy and hold. */
const BacktestSummary = ({ result }) => {
  const rows = seriesOf(result);
  const remarks = result.strategies.flatMap((s) =>
    [s.error, ...(s.notes || [])].filter(Boolean).map((text) => ({ title: s.title, text }))
  );
  return (
    <Card
      title={`${result.ticker} from ${date(result.first_day)} to ${date(result.last_day)}`}
      className="bt-summary"
    >
      <p className="bt-summary__answer">{summarize(result)}</p>
      <div className="table-scroll">
        <table className="table">
          <thead>
            <tr>
              <th>Strategy</th>
              {HEADERS.map(([title, hint]) => (
                <th className="num" key={title}>
                  {title} <Hint>{hint}</Hint>
                </th>
              ))}
              <th className="num">
                Against holding{' '}
                <Hint>
                  The gap in the Sharpe ratio to buy and hold, and the range it would fall in for
                  95% of resampled histories. When the range includes zero, luck can explain the
                  gap.
                </Hint>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ key, title, color, strategy, metrics }) => {
              const m = metrics || strategy.metrics;
              const benchmark = key === BENCHMARK;
              return (
                <tr key={key}>
                  <td>
                    <span className="bt-key" style={{ background: color }} aria-hidden="true" />
                    {title}
                  </td>
                  <td className={`num ${tone(m.total_return)}`}>
                    {ratioPercent(m.total_return, { digits: 1, signed: true })}
                  </td>
                  <td className="num">{ratioPercent(m.cagr, { digits: 1, signed: true })}</td>
                  <td className="num">{ratioPercent(m.max_drawdown, { digits: 1 })}</td>
                  <td className="num">{number(m.sharpe)}</td>
                  <td className="num">{ratioPercent(m.exposure, { digits: 0 })}</td>
                  <td className="num">{benchmark ? '—' : number(m.trades, 0)}</td>
                  <td className="num">
                    {benchmark || !isNumber(m.win_rate)
                      ? '—'
                      : ratioPercent(m.win_rate, { digits: 0 })}
                  </td>
                  <td className="num">
                    {benchmark ? <span className="muted">—</span> : <Verdict strategy={strategy} />}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {remarks.length > 0 && (
        <ul className="bt-summary__remarks">
          {remarks.map(({ title, text }) => (
            <li key={title + text}>
              <strong>{title}.</strong> {text}
            </li>
          ))}
        </ul>
      )}
      <p className="bt-summary__note">
        Orders fill at the next open with {percent(result.assumptions.slippage_bps / 100)} slippage,
        on prices adjusted for splits and dividends. The more variants you try on the same period,
        the more likely one looks good by luck.
      </p>
    </Card>
  );
};

export default BacktestSummary;

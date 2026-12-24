import Card from '@/components/ui/Card';
import ColumnTitle from '@/components/ui/ColumnTitle';
import Verdict from '@/components/ui/Verdict';
import { SeriesKey } from '@/components/ui/GrowthChart';
import { date, isNumber, number, percent, ratioPercent, tone } from '@/utils/format';
import { BENCHMARK, seriesOf, summarize } from './backtestText';
import { fromServer, t } from '@/i18n';

const HEADERS = [
  [
    t('Return'),
    t('Profit or loss over the whole period, with trading costs and profits reinvested.'),
  ],
  [t('Per year'), t('The same growth as a steady yearly rate.')],
  [
    t('Deepest fall'),
    t('The worst drop from a previous high: the loss you would have had to sit through.'),
  ],
  ['Sharpe', t('Return per unit of risk. The fairest single number to compare strategies by.')],
  [t('In the market'), t('Share of the time with an open position.')],
  [t('Trades'), t('Finished round trips, a buy and its sell.')],
  [t('Win rate'), t('Share of trades that ended with a profit.')],
  [
    t('Against holding'),
    t(
      'The gap in the Sharpe ratio to buy and hold, and the range it would fall in for 95% of resampled histories. When the range includes zero, luck can explain the gap.'
    ),
  ],
];

/** The answer in words, then every strategy next to buy and hold. */
const BacktestSummary = ({ result }) => {
  const rows = seriesOf(result);
  const remarks = result.strategies.flatMap((s) =>
    [s.error, ...(s.notes || [])]
      .filter(Boolean)
      .map((text) => ({ title: s.title, text: fromServer(text) }))
  );
  return (
    <Card
      title={t('{ticker} from {first} to {last}', {
        ticker: result.ticker,
        first: date(result.first_day),
        last: date(result.last_day),
      })}
    >
      <p className="lead">{summarize(result)}</p>
      <div className="table-scroll">
        <table className="table table--wide">
          <thead>
            <tr>
              <th>{t('Strategy')}</th>
              {HEADERS.map(([title, hint]) => (
                <th className="num" key={title}>
                  <ColumnTitle hint={hint}>{title}</ColumnTitle>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ key, title, color, strategy, metrics }) => {
              const m = metrics || strategy.metrics;
              const benchmark = key === BENCHMARK;
              return (
                <tr key={key}>
                  <td>
                    <SeriesKey color={color} />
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
        <ul className="bt-remarks">
          {remarks.map(({ title, text }) => (
            <li key={title + text}>
              <strong>{title}.</strong> {text}
            </li>
          ))}
        </ul>
      )}
      <p className="note">
        {t(
          'Orders fill at the next open with {slippage} slippage, on prices adjusted for splits and dividends. The more variants you try on the same period, the more likely one looks good by luck.',
          { slippage: percent(result.assumptions.slippage_bps / 100) }
        )}
      </p>
    </Card>
  );
};

export default BacktestSummary;

import Hint from '@/components/ui/Hint';
import { isNumber, number, percent, tone } from '@/utils/format';
import './KpiCards.scss';

/** The five figures of a result in one strip, each with a plain explanation. */
const KpiCards = ({ data: overview, loading }) => {
  // Without a single trade the figures are unknown, not zero.
  const data = overview?.total_trades ? overview : null;
  const drawdown = isNumber(data?.max_drawdown) ? -Math.abs(Number(data.max_drawdown)) : null;
  const cards = [
    {
      label: 'Total return',
      value: percent(data?.total_pnl, { signed: true }),
      tone: tone(data?.total_pnl),
      hint: 'Profit or loss over the whole period, in percent.',
    },
    {
      label: 'Win rate',
      value: percent(data?.win_rate, { digits: 0 }),
      hint: 'Share of trades that ended with a profit.',
    },
    {
      label: 'Average trade',
      value: percent(data?.average_pnl, { signed: true }),
      tone: tone(data?.average_pnl),
      hint: 'The result of one trade on average.',
    },
    {
      label: 'Max drawdown',
      value: percent(drawdown),
      tone: drawdown ? 'negative' : '',
      hint: 'The deepest fall from a previous high: the worst loss you would have had to sit through.',
    },
    {
      label: 'Sharpe ratio',
      value: number(data?.sharpe_ratio, 2),
      hint: 'Return per unit of risk. Above 1 is good, above 2 very good, below 0 the strategy lost money.',
    },
  ];

  return (
    <dl className={`stats${loading ? ' is-loading' : ''}`}>
      {cards.map((card) => (
        <div className="stats__cell" key={card.label}>
          <dt className="stats__label">
            {card.label}
            <Hint>{card.hint}</Hint>
          </dt>
          <dd className={`stats__value num ${card.tone || ''}`}>{loading ? '…' : card.value}</dd>
        </div>
      ))}
    </dl>
  );
};

export default KpiCards;

import Hint from '@/components/ui/Hint';
import { money, number, percent, signedMoney, tone } from '@/utils/format';
import { t } from '@/i18n';
import './KpiCards.scss';

/** The five figures of a result in one strip, each with a plain explanation. */
const KpiCards = ({ summary, loading }) => {
  const drawdown = summary?.max_drawdown;
  const cards = [
    {
      label: t('Total profit'),
      value: signedMoney(summary?.total),
      tone: tone(summary?.total),
      hint: t(
        'What the closed trades of your strategies earned together. Shares still held do not count yet.'
      ),
    },
    {
      label: t('Win rate'),
      value: percent(summary?.win_rate, { digits: 0 }),
      hint: t('Share of closed trades that ended with a profit.'),
    },
    {
      label: t('Average trade'),
      value: signedMoney(summary?.average),
      tone: tone(summary?.average),
      hint: t('The result of one closed trade on average.'),
    },
    {
      label: t('Max drawdown'),
      value: money(drawdown ? -drawdown : drawdown),
      tone: drawdown ? 'negative' : '',
      hint: t('The deepest fall of the total profit from a previous high.'),
    },
    {
      label: t('Sharpe ratio'),
      value: number(summary?.sharpe, 2),
      hint: t(
        'The daily result compared with how much it swings, per year. Above 1 is good, above 2 very good, below 0 the strategies lose money. Known after 20 trading days.'
      ),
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

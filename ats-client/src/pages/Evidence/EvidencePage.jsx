import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import PageHeader from '@/components/ui/PageHeader';
import Card from '@/components/ui/Card';
import ColumnTitle from '@/components/ui/ColumnTitle';
import Segmented from '@/components/ui/Segmented';
import EmptyState from '@/components/ui/EmptyState';
import GrowthChart, { SeriesKey } from '@/components/ui/GrowthChart';
import Verdict from '@/components/ui/Verdict';
import LoaderSpinner from '@/components/LoadingComponents/LoaderSpinner';
import CrossIcon from '@/assets/svg/cross.svg?react';
import { date, number, percent, ratioPercent, tone } from '@/utils/format';
import { fetchEvidence } from '../../services/advisorService';
import { strategyName } from '../Advisor/advisorText';
import {
  answer,
  chance,
  colorOf,
  GROUPS,
  linesOf,
  pickedSettings,
  rankedOf,
  yearsAhead,
} from './evidenceText';
import { t } from '@/i18n';
import T from '@/i18n/T';
import './EvidencePage.scss';

const HEADERS = [
  [
    t('Return'),
    t('Profit or loss over the whole period, with trading costs and profits reinvested.'),
  ],
  [t('Per year'), t('The same growth as a steady yearly rate.')],
  [
    t('Max drawdown'),
    t('The worst drop from a previous high: the loss you would have had to sit through.'),
  ],
  ['Sharpe', t('Return per unit of risk. The fairest single number to compare strategies by.')],
  [t('Years ahead'), t('In how many years it earned more than buy and hold.')],
  [
    t('Against holding'),
    t(
      'The gap in the Sharpe ratio to buy and hold, and the range it would fall in for 95% of resampled histories. When the range includes zero, luck can explain the gap.'
    ),
  ],
];

const Name = ({ name }) => (
  <>
    <SeriesKey color={colorOf(name)} />
    {strategyName(name)}
  </>
);

/** The answer in words, then every strategy in the order of return for risk. */
const Results = ({ evidence }) => {
  const { benchmark, evaluation } = evidence;
  return (
    <Card
      title={t('{first} to {last}', { first: date(evaluation.first), last: date(evaluation.last) })}
    >
      <p className="lead">{answer(evidence)}</p>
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
            {rankedOf(evidence).map((item) => {
              const m = item.metrics;
              const holding = item.name === benchmark.name;
              return (
                <tr key={item.name} className={holding ? 'is-benchmark' : ''}>
                  <td>
                    <Name name={item.name} />
                  </td>
                  <td className={`num ${tone(m.total_return)}`}>
                    {ratioPercent(m.total_return, { digits: 0, signed: true })}
                  </td>
                  <td className="num">{ratioPercent(m.cagr, { digits: 1, signed: true })}</td>
                  <td className="num">{ratioPercent(m.max_drawdown, { digits: 0 })}</td>
                  <td className="num">{number(m.sharpe)}</td>
                  <td className="num">
                    {holding
                      ? '—'
                      : t('{years} of {all}', {
                          years: yearsAhead(item, benchmark),
                          all: Object.keys(item.per_year).length,
                        })}
                  </td>
                  <td className="num">
                    <Verdict strategy={item} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="note">
        {t(
          'The same money in each of {count} instruments, orders filled at the next open with {slippage} slippage, on prices adjusted for splits and dividends. Past results do not promise future ones; this is not investment advice.',
          {
            count: evidence.universe.length,
            slippage: percent(evidence.slippage_bps / 100),
          }
        )}
      </p>
    </Card>
  );
};

const Growth = ({ evidence }) => {
  const [kind, setKind] = useState('model');
  return (
    <Card
      title={t('Growth')}
      hint={t(
        'How the capital would have grown or shrunk since the first day, in percent. All lines start from the same money on the same day.'
      )}
      actions={
        <Segmented
          label={t('Strategies in the chart')}
          options={GROUPS}
          value={kind}
          onChange={setKind}
          size="sm"
        />
      }
    >
      <GrowthChart data={evidence.curve} series={linesOf(evidence, kind)} />
    </Card>
  );
};

/** A year that earned more than buy and hold: not by the shade of its cell alone. */
const Ahead = () => (
  <svg
    className="evidence-years__mark"
    viewBox="0 0 8 8"
    width="8"
    height="8"
    role="img"
    aria-label={t('ahead of buy and hold')}
  >
    <path d="M4 1 7.5 7h-7z" fill="currentColor" />
  </svg>
);

/** Yearly returns; a year ahead of buy and hold is marked. */
const Years = ({ evidence }) => {
  const { benchmark, evaluation } = evidence;
  const years = Object.keys(benchmark.per_year);
  const rows = [benchmark, ...rankedOf(evidence).filter((s) => s.name !== benchmark.name)];
  return (
    <Card
      title={t('Year by year')}
      subtitle={t(
        'A shaded year with a triangle earned more than buy and hold. {year} runs to {date}.',
        { year: years.at(-1), date: date(evaluation.last) }
      )}
    >
      <div className="table-scroll">
        <table className="table evidence-years">
          <thead>
            <tr>
              <th>{t('Strategy')}</th>
              {years.map((year) => (
                <th className="num" key={year}>
                  {year}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((item) => (
              <tr key={item.name} className={item === benchmark ? 'is-benchmark' : ''}>
                <td>
                  <Name name={item.name} />
                </td>
                {years.map((year) => {
                  const value = item.per_year[year];
                  const ahead = item !== benchmark && value > benchmark.per_year[year];
                  return (
                    <td key={year} className={`num ${ahead ? 'is-ahead' : ''}`}>
                      {ahead && <Ahead />}
                      {ratioPercent(value, { digits: 1, signed: true })}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
};

const Method = ({ evidence }) => {
  const { search, evaluation, first_test_year: firstYear } = evidence;
  const first = new Date(evaluation.first).getFullYear();
  return (
    <div className="evidence__pair">
      <Card title={t('How it was tested')}>
        <ol className="evidence__steps">
          <li>
            {t(
              'Every January the models were trained again, only on the years before. The first test year was {year}.',
              { year: firstYear }
            )}
          </li>
          <li>
            {t(
              'From {year} on, the settings for a year were the ones with the best results in the earlier test years. Nobody could pick them with hindsight.',
              { year: first }
            )}
          </li>
          <li>{t('The signals of all years were then traded in one run, with costs.')}</li>
        </ol>
      </Card>
      {search && (
        <Card
          title={t('Could the best one be luck?')}
          hint={t(
            "White's Reality Check over all variants. Hansen's SPA test, which is less sensitive to poor variants, says {chance}.",
            { chance: chance(search.spa) }
          )}
        >
          <p className="evidence__luck">
            <T
              text="{variants} variants of the models were tried, and among so many some look good by chance. Even if none of them had any skill, the best would look at least this good in {chance} of histories. Skill would need less than 5%."
              variants={search.variants}
              chance={<strong>{chance(search.reality_check)}</strong>}
            />
          </p>
        </Card>
      )}
    </div>
  );
};

/** What each model was allowed to use, year after year. */
const Settings = ({ evidence }) => (
  <Card
    title={t('Settings picked for each year')}
    subtitle={t('A model that keeps changing its settings has not found anything stable')}
  >
    <div className="table-scroll">
      <table className="table">
        <thead>
          <tr>
            <th>{t('Model')}</th>
            <th>{t('Years')}</th>
            <th>{t('Settings')}</th>
            <th className="num">{t('Looks ahead')}</th>
            <th className="num">
              <ColumnTitle hint={t('The predicted chance of a rise a position needs.')}>
                {t('Buys above')}
              </ColumnTitle>
            </th>
            <th className="num">{t('Shorts')}</th>
          </tr>
        </thead>
        <tbody>
          {evidence.strategies
            .filter((s) => s.choices)
            .flatMap((s) =>
              pickedSettings(s).map((row, i) => (
                <tr key={`${s.name}-${row.years}`}>
                  <td>{i === 0 && <Name name={s.name} />}</td>
                  <td className="tnum">{row.years}</td>
                  <td>{row.settings}</td>
                  <td className="num">{row.horizon}</td>
                  <td className="num">{row.entry}</td>
                  <td className="num">{row.shorts}</td>
                </tr>
              ))
            )}
        </tbody>
      </table>
    </div>
  </Card>
);

const EvidencePage = () => {
  const [evidence, setEvidence] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    fetchEvidence()
      .then(setEvidence)
      .catch(() => setFailed(true));
  }, []);

  return (
    <div className="page">
      <PageHeader
        title={t('Evidence')}
        description={t(
          'How the strategies did in years they had never seen, against simply holding the market. The advisor works from these results.'
        )}
      >
        <Link to="/advisor" className="btn btn--secondary">
          <ArrowLeft aria-hidden="true" />
          {t('Advisor')}
        </Link>
      </PageHeader>
      {failed && (
        <Card>
          <EmptyState doodle={CrossIcon} title={t('No walk-forward results yet')}>
            {t('The evaluation of the strategies on unseen years is not on this server yet.')}
          </EmptyState>
        </Card>
      )}
      {!failed && !evidence && (
        <div className="app-loading app-loading--inline">
          <LoaderSpinner />
        </div>
      )}
      {evidence && (
        <div className="evidence">
          <Results evidence={evidence} />
          <Growth evidence={evidence} />
          <Years evidence={evidence} />
          <Method evidence={evidence} />
          <Settings evidence={evidence} />
        </div>
      )}
    </div>
  );
};

export default EvidencePage;

import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Compass } from 'lucide-react';
import { toast } from 'react-hot-toast';
import PageHeader from '@/components/ui/PageHeader';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import ColumnTitle from '@/components/ui/ColumnTitle';
import Segmented from '@/components/ui/Segmented';
import EmptyState from '@/components/ui/EmptyState';
import CircleIcon from '@/assets/svg/circle.svg?react';
import CrossIcon from '@/assets/svg/cross.svg?react';
import { reasonOf } from '@/utils/errors';
import { ratioPercent, date, number, tone } from '@/utils/format';
import { fetchAdvisorInfo, requestAdvice } from '../../services/advisorService';
import { FALLBACK_PRESETS, PRESETS, presetFields, reasonText, strategyName } from './advisorText';
import { plural, t } from '@/i18n';
import './AdvisorPage.scss';

/** A share or a chance: 0.55 -> 55% */
const share = (value) => ratioPercent(value, { digits: 0 });

/** How much loss the user can bear, and for how long. */
const ProfileForm = ({ presets, onSubmit, running }) => {
  const [preset, setPreset] = useState('balanced');
  const [fields, setFields] = useState(presetFields(presets.balanced));

  const choosePreset = (value) => {
    setPreset(value);
    if (value !== 'custom') setFields(presetFields(presets[value]));
  };

  const change = (name) => (e) => {
    setPreset('custom');
    setFields({ ...fields, [name]: e.target.value });
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    onSubmit({
      max_drawdown: Number(fields.maxDrawdown) / 100,
      horizon_years: Number(fields.horizon),
      confidence: Number(fields.confidence) / 100,
      max_volatility: fields.maxVolatility === '' ? null : Number(fields.maxVolatility) / 100,
    });
  };

  return (
    <Card
      as="form"
      className="side-form split__side--sticky"
      title={t('Your risk')}
      onSubmit={handleSubmit}
    >
      <div className="side-form__fields">
        <Segmented
          label={t('Risk profile')}
          options={PRESETS}
          value={preset}
          onChange={choosePreset}
          block
        />
        <Field
          label={t('Largest fall you can bear')}
          htmlFor="advisor-drawdown"
          hint={t(
            'From a peak of your capital to the following low. The advisor keeps the expected worst fall within this limit.'
          )}
        >
          <div className="input-unit">
            <input
              id="advisor-drawdown"
              type="number"
              min="1"
              max="90"
              step="1"
              required
              value={fields.maxDrawdown}
              onChange={change('maxDrawdown')}
            />
            <span className="input-unit__text">%</span>
          </div>
        </Field>
        <Field label={t('Invested for')} htmlFor="advisor-horizon">
          <div className="input-unit">
            <input
              id="advisor-horizon"
              type="number"
              min="0.5"
              max="30"
              step="0.5"
              required
              value={fields.horizon}
              onChange={change('horizon')}
            />
            <span className="input-unit__text">
              {plural(Number(fields.horizon), 'year', 'years')}
            </span>
          </div>
        </Field>
        <Field
          label={t('How sure')}
          htmlFor="advisor-confidence"
          hint={t('On how many of the simulated futures the fall has to stay within your limit.')}
        >
          <div className="input-unit">
            <input
              id="advisor-confidence"
              type="number"
              min="50"
              max="99"
              step="1"
              required
              value={fields.confidence}
              onChange={change('confidence')}
            />
            <span className="input-unit__text">%</span>
          </div>
        </Field>
        <Field
          label={t('Yearly volatility at most')}
          htmlFor="advisor-volatility"
          hint={t('How much the capital may swing in a year. Leave it empty for no limit.')}
        >
          <div className="input-unit">
            <input
              id="advisor-volatility"
              type="number"
              min="1"
              max="100"
              step="1"
              placeholder={t('No limit')}
              value={fields.maxVolatility}
              onChange={change('maxVolatility')}
            />
            <span className="input-unit__text">%</span>
          </div>
        </Field>
      </div>
      <button
        type="submit"
        className="btn btn--primary btn--block side-form__submit"
        disabled={running}
      >
        <Compass aria-hidden="true" />
        {running ? t('Simulating…') : t('Recommend')}
      </button>
    </Card>
  );
};

const Recommendation = ({ result }) => {
  const r = result.recommendation;
  const pick = result.candidates.find((c) => c.name === r.strategy);
  const years = result.profile.horizon_years;
  const limit = share(result.profile.max_drawdown);
  return (
    <Card title={t('Recommendation')}>
      <p className="lead">
        {r.strategy === 'cash' ? (
          t('Keep the money in cash')
        ) : (
          <>
            {strategyName(r.strategy)}
            <span className="advice__share">
              {' '}
              {r.allocation < 1
                ? t('with {share} of your capital, {rest} in cash', {
                    share: share(r.allocation),
                    rest: share(1 - r.allocation),
                  })
                : t('with {share} of your capital', { share: share(r.allocation) })}
            </span>
          </>
        )}
      </p>
      <p className="advice__reason">{reasonText(r)}</p>
      {pick && (
        <dl className="advice__stats">
          <div>
            <dt>{plural(years, 'Median after {n} year', 'Median after {n} years')}</dt>
            <dd className={tone(pick.horizon_return.median)}>
              {ratioPercent(pick.horizon_return.median, { digits: 1, signed: true })}
            </dd>
          </div>
          <div>
            <dt>{t('Bad case, 1 in 20')}</dt>
            <dd className={tone(pick.horizon_return.p05)}>
              {ratioPercent(pick.horizon_return.p05, { digits: 1, signed: true })}
            </dd>
          </div>
          <div>
            <dt>{t('Chance of a loss')}</dt>
            <dd>{share(pick.probability_of_loss)}</dd>
          </div>
          <div>
            <dt>{t('Chance of a fall over {limit}', { limit })}</dt>
            <dd>{share(pick.drawdown.probability_beyond_limit)}</dd>
          </div>
        </dl>
      )}
    </Card>
  );
};

const COLUMNS = [
  [t('Share'), t('The part of your capital in the strategy, the rest stays in cash.')],
  [t('Median'), t('Half of the simulated futures end above this result, half below.')],
  [t('Bad case'), t('Only 1 in 20 simulated futures ends below this result.')],
  [t('Loss'), t('Chance of ending with less money than you started with.')],
  [t('Fall over limit'), t('Chance that the capital falls further than you can bear on the way.')],
  [t('Best'), t('On how many futures it ends above all the other strategies.')],
  [t('Beats holding'), t('On how many futures it ends above simply holding the market.')],
];

const Candidates = ({ result }) => (
  <Card
    title={t('All strategies')}
    subtitle={t(
      'Each with the largest share of capital that keeps within your limit, the rest in cash'
    )}
  >
    <div className="table-scroll">
      <table className="table table--wide candidates">
        <thead>
          <tr>
            <th>{t('Strategy')}</th>
            {COLUMNS.map(([title, hint]) => (
              <th className="num" key={title}>
                <ColumnTitle hint={hint}>{title}</ColumnTitle>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.candidates.map((c) => (
            <tr
              key={c.name}
              className={c.name === result.recommendation.strategy ? 'is-picked' : ''}
            >
              <td>{strategyName(c.name)}</td>
              <td className="num">{share(c.allocation)}</td>
              <td className={`num ${tone(c.horizon_return.median)}`}>
                {ratioPercent(c.horizon_return.median, { digits: 1, signed: true })}
              </td>
              <td className={`num ${tone(c.horizon_return.p05)}`}>
                {ratioPercent(c.horizon_return.p05, { digits: 1, signed: true })}
              </td>
              <td className="num">{share(c.probability_of_loss)}</td>
              <td className="num">{share(c.drawdown.probability_beyond_limit)}</td>
              <td className="num">{share(c.best_on_paths)}</td>
              <td className="num">{c.beats_benchmark === null ? '—' : share(c.beats_benchmark)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
    <p className="note">
      {t(
        '{count} simulated futures of {length}, resampled in blocks of about a month from the days {first} to {last}. On those days every strategy traded only with models trained before (walk-forward). Past results do not promise future ones; this is not investment advice.',
        {
          count: number(result.method.reps, 0),
          length: plural(result.profile.horizon_years, '{n} year', '{n} years'),
          first: date(result.source.evaluation.first),
          last: date(result.source.evaluation.last),
        }
      )}
    </p>
  </Card>
);

const AdvisorPage = () => {
  const [info, setInfo] = useState(null);
  const [unavailable, setUnavailable] = useState(null);
  const [result, setResult] = useState(null);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    fetchAdvisorInfo()
      .then(setInfo)
      .catch((err) => setUnavailable(reasonOf(err, t('The advisor is not available right now.'))));
  }, []);

  const handleSubmit = async (profile) => {
    setRunning(true);
    try {
      setResult(await requestAdvice(profile));
    } catch (err) {
      toast.error(reasonOf(err, t('The advisor could not answer, try other limits')));
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="page">
      <PageHeader
        title={t('Strategy advisor')}
        description={t(
          'Say how much loss you can bear and for how long. The advisor checks which strategy, and which share of your capital, fits that limit on years the strategies had never seen.'
        )}
      >
        {!unavailable && (
          <Link to="/advisor/evidence" className="btn btn--secondary">
            {t('See the evidence')}
          </Link>
        )}
      </PageHeader>
      {unavailable ? (
        <Card>
          <EmptyState doodle={CrossIcon} title={t('No walk-forward results yet')}>
            {t(
              'The advisor works from the walk-forward evaluation of the strategies, which is not on this server yet.'
            )}
          </EmptyState>
        </Card>
      ) : (
        <div className="split split--results">
          <ProfileForm
            presets={info?.presets || FALLBACK_PRESETS}
            onSubmit={handleSubmit}
            running={running}
          />
          <div className="split__main">
            {result ? (
              <>
                <Recommendation result={result} />
                <Candidates result={result} />
              </>
            ) : (
              <Card>
                <EmptyState doodle={CircleIcon} title={t('No recommendation yet')}>
                  {t(
                    'Pick a profile or set your own limits, then ask for a recommendation. It takes a few seconds: the advisor simulates thousands of possible futures.'
                  )}
                </EmptyState>
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

export default AdvisorPage;

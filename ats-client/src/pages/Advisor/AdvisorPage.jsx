import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Compass } from 'lucide-react';
import { toast } from 'react-hot-toast';
import PageHeader from '@/components/ui/PageHeader';
import Card from '@/components/ui/Card';
import Field from '@/components/ui/Field';
import Segmented from '@/components/ui/Segmented';
import EmptyState from '@/components/ui/EmptyState';
import CircleIcon from '@/assets/svg/circle.svg?react';
import CrossIcon from '@/assets/svg/cross.svg?react';
import { ratioPercent, date, tone } from '@/utils/format';
import { fetchAdvisorInfo, requestAdvice } from '../../services/advisorService';
import { FALLBACK_PRESETS, PRESETS, presetFields, reasonText, strategyName } from './advisorText';
import './AdvisorPage.scss';

const share = (value) => `${Math.round(value * 100)}%`;
const chance = (value) =>
  value === null || value === undefined ? '—' : `${Math.round(value * 100)}%`;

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
    <Card as="form" className="advisor-form" title="Your risk" onSubmit={handleSubmit}>
      <div className="advisor-form__fields">
        <Segmented
          label="Risk profile"
          options={PRESETS}
          value={preset}
          onChange={choosePreset}
          size="sm"
          block
        />
        <Field
          label="Largest fall you can bear"
          htmlFor="advisor-drawdown"
          hint="From a peak of your capital to the following low. The advisor keeps the expected worst fall within this limit."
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
        <Field label="Invested for" htmlFor="advisor-horizon">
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
            <span className="input-unit__text">years</span>
          </div>
        </Field>
        <Field
          label="How sure"
          htmlFor="advisor-confidence"
          hint="On how many of the simulated futures the fall has to stay within your limit."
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
        <Field label="Yearly volatility at most" htmlFor="advisor-volatility" help="Optional.">
          <div className="input-unit">
            <input
              id="advisor-volatility"
              type="number"
              min="1"
              max="100"
              step="1"
              placeholder="No limit"
              value={fields.maxVolatility}
              onChange={change('maxVolatility')}
            />
            <span className="input-unit__text">%</span>
          </div>
        </Field>
      </div>
      <button
        type="submit"
        className="btn btn--primary btn--block advisor-form__run"
        disabled={running}
      >
        <Compass aria-hidden="true" />
        {running ? 'Simulating…' : 'Recommend'}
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
    <Card title="Recommendation" className="advice">
      <p className="advice__pick">
        {r.strategy === 'cash' ? (
          'Keep the money in cash'
        ) : (
          <>
            {strategyName(r.strategy)}
            <span className="advice__share">
              {' '}
              with {share(r.allocation)} of your capital
              {r.allocation < 1 && `, ${share(1 - r.allocation)} in cash`}
            </span>
          </>
        )}
      </p>
      <p className="advice__reason">{reasonText(r)}</p>
      {pick && (
        <div className="advice__stats">
          <div className="advice__stat">
            <span>
              Median after {years} {years === 1 ? 'year' : 'years'}
            </span>
            <strong className={tone(pick.horizon_return.median)}>
              {ratioPercent(pick.horizon_return.median, { digits: 1, signed: true })}
            </strong>
          </div>
          <div className="advice__stat">
            <span>Bad case, 1 in 20</span>
            <strong className={tone(pick.horizon_return.p05)}>
              {ratioPercent(pick.horizon_return.p05, { digits: 1, signed: true })}
            </strong>
          </div>
          <div className="advice__stat">
            <span>Chance of a loss</span>
            <strong>{chance(pick.probability_of_loss)}</strong>
          </div>
          <div className="advice__stat">
            <span>Chance of a fall over {limit}</span>
            <strong>{chance(pick.drawdown.probability_beyond_limit)}</strong>
          </div>
        </div>
      )}
    </Card>
  );
};

const Candidates = ({ result }) => (
  <Card
    title="All strategies"
    subtitle="Each with the largest share of capital that keeps within your limit, the rest in cash"
  >
    <div className="table-scroll">
      <table className="table">
        <thead>
          <tr>
            <th>Strategy</th>
            <th className="num">Share</th>
            <th className="num">Median</th>
            <th className="num">Bad case</th>
            <th className="num">Loss</th>
            <th className="num">Fall over limit</th>
            <th className="num">Best</th>
            <th className="num">Beats buy-and-hold</th>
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
              <td className="num">{chance(c.probability_of_loss)}</td>
              <td className="num">{chance(c.drawdown.probability_beyond_limit)}</td>
              <td className="num">{chance(c.best_on_paths)}</td>
              <td className="num">
                {c.beats_benchmark === null ? '—' : chance(c.beats_benchmark)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
    <p className="advisor__note">
      {result.method.reps.toLocaleString('en-US')} simulated futures of{' '}
      {result.profile.horizon_years} years, resampled in blocks of about a month from the days{' '}
      {date(result.source.evaluation.first)} to {date(result.source.evaluation.last)}. On those days
      every strategy traded only with models trained before (walk-forward). Past results do not
      promise future ones; this is not investment advice.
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
      .catch((err) =>
        setUnavailable(err?.response?.data?.detail || 'The advisor is not available right now.')
      );
  }, []);

  const handleSubmit = async (profile) => {
    setRunning(true);
    try {
      setResult(await requestAdvice(profile));
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'The advisor could not answer, try other limits');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="page">
      <PageHeader
        title="Strategy advisor"
        description="Say how much loss you can bear and for how long. The advisor checks which strategy, and which share of your capital, fits that limit on years the strategies had never seen."
      >
        {!unavailable && (
          <Link to="/advisor/evidence" className="btn btn--secondary">
            See the evidence
          </Link>
        )}
      </PageHeader>
      {unavailable ? (
        <Card>
          <EmptyState doodle={CrossIcon} title="No walk-forward results yet">
            The advisor works from the walk-forward evaluation of the strategies, which is not on
            this server yet.
          </EmptyState>
        </Card>
      ) : (
        <div className="advisor">
          <ProfileForm
            presets={info?.presets || FALLBACK_PRESETS}
            onSubmit={handleSubmit}
            running={running}
          />
          <div className="advisor__results">
            {result ? (
              <>
                <Recommendation result={result} />
                <Candidates result={result} />
              </>
            ) : (
              <Card>
                <EmptyState doodle={CircleIcon} title="No recommendation yet">
                  Pick a profile or set your own limits on the left, then ask for a recommendation.
                  It takes a few seconds: the advisor simulates thousands of possible futures.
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

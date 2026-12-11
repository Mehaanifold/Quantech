import { useEffect, useRef, useState } from 'react';
import type { components } from './api';
import RebalancingTools from './RebalancingTools';
import type { PortfolioSnapshot } from './PortfolioEntry';
import { useGovernance } from './GovernanceContext';
import CalibrationResearch from './CalibrationResearch';

type Status = components['schemas']['ClassifierStatus'];
type Classification = components['schemas']['Classification'];
type Explanation = components['schemas']['Explanation'];
type Global = components['schemas']['GlobalShap'];
const percent = (value: number) => new Intl.NumberFormat('en-IN', {
  style: 'percent', maximumFractionDigits: 2,
}).format(value);
const signed = (value: number) => (value >= 0 ? '+' : '') + value.toFixed(3);

function Waterfall({ explanation }: { explanation: Explanation }) {
  const rows = [];
  let running = explanation.base_value;
  for (const row of explanation.contributions) {
    const start = running;
    running += row.contribution;
    rows.push({ ...row, start, end: running });
  }
  const minimum = Math.min(0, explanation.base_value, ...rows.flatMap(r => [r.start, r.end]));
  const maximum = Math.max(0, explanation.base_value, ...rows.flatMap(r => [r.start, r.end]));
  const span = maximum - minimum || 1;
  const x = (value: number) => 230 + (value - minimum) / span * 400;
  return <div className="shap-chart">
    <svg viewBox={'0 0 720 ' + (rows.length * 30 + 100)} role="img"
      aria-label={explanation.class_name + ' SHAP waterfall in raw class margin units'}>
      <line x1={x(0)} x2={x(0)} y1="10" y2={rows.length * 30 + 72} stroke="#bbc9bd"/>
      <text x="4" y="24">Model baseline</text><text x="650" y="24">{signed(explanation.base_value)}</text>
      {rows.map((row, i) => <g key={row.feature}>
        <text x="4" y={55 + i * 30}>{row.label}</text>
        <rect x={Math.min(x(row.start), x(row.end))} y={40 + i * 30}
          width={Math.max(1, Math.abs(x(row.end) - x(row.start)))} height="19"
          fill={row.contribution >= 0 ? '#a6462e' : '#286c55'}>
          <title>{row.label + ' ' + signed(row.contribution) + ' raw margin'}</title>
        </rect>
        <text x="650" y={55 + i * 30}>{signed(row.contribution)}</text>
      </g>)}
      <text x="4" y={rows.length * 30 + 65}>Final raw score</text>
      <text x="650" y={rows.length * 30 + 65}>{signed(explanation.raw_score)}</text>
    </svg>
  </div>;
}

export default function VolatilityClassifier({ portfolio }: { portfolio?: PortfolioSnapshot }) {
  const { headers } = useGovernance();
  const [status, setStatus] = useState<Status>();
  const [global, setGlobal] = useState<Global>();
  const [weights, setWeights] = useState<Record<string, string>>({});
  const [result, setResult] = useState<Classification>();
  const [error, setError] = useState('');
  const [settingsError, setSettingsError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [loading, setLoading] = useState(false);
  const [target, setTarget] = useState<'predicted' | 'High'>('predicted');
  const pending = useRef<AbortController>();
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const responses = await Promise.all(['/model/status', '/model/shap-global'].map(path =>
          fetch('/api' + path, { signal: controller.signal })));
        const [metadata, importance] = await Promise.all(responses.map(r => r.json()));
        if (!responses[0].ok || !responses[1].ok) throw new Error(metadata.detail?.message ?? importance.detail?.message ?? 'Classifier artifacts could not load.');
        setStatus(metadata); setGlobal(importance); setSettingsError('');
        if (portfolio) {
          setWeights(Object.fromEntries((metadata as Status).assets.map(asset => [asset, String((portfolio.weights[asset] ?? 0) * 100)])));
        } else {
          const entries = Object.entries((metadata as Status).example_weights);
          let remaining = 1000000;
          setWeights(Object.fromEntries(entries.map(([key, value], index) => {
            const units = index === entries.length - 1 ? remaining : Math.round(value * 1000000);
            remaining -= units;
            return [key, String(units / 10000)];
          })));
        }
      } catch (e) {
        if (!controller.signal.aborted) setSettingsError(e instanceof Error ? e.message : String(e));
      }
    }
    void load();
    return () => { controller.abort(); pending.current?.abort(); };
  }, [attempt, portfolio]);
  function invalidate() {
    pending.current?.abort(); setResult(undefined); setError(''); setLoading(false);
  }
  async function classify() {
    invalidate();
    const controller = new AbortController();
    pending.current = controller;
    setLoading(true);
    try {
      const body = Object.fromEntries(Object.entries(weights).map(([key, value]) => [key, Number(value) / 100]));
      if (Object.values(body).some(v => !Number.isFinite(v) || v < 0) ||
        Math.abs(Object.values(body).reduce((a, b) => a + b, 0) - 1) > 1e-8) {
        throw new Error('Enter nonnegative weights totaling 100%.');
      }
      const response = await fetch('/api/portfolio/classify', {
        method: 'POST', headers: { 'Content-Type': 'application/json', ...headers },
        body: JSON.stringify({ weights: body, as_of: status!.as_of }), signal: controller.signal,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(Array.isArray(data.detail) ? data.detail.map((e: { msg: string }) => e.msg).join(' ') : data.detail?.message ?? 'Classification failed.');
      if (!controller.signal.aborted) setResult(data);
    } catch (e) {
      if (!controller.signal.aborted) setError(e instanceof Error ? e.message : String(e));
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }
  if (settingsError) return <section role="alert"><h2>Volatility classifier unavailable</h2><p>{settingsError}</p>
    <button onClick={() => { setSettingsError(''); setAttempt(a => a + 1); }}>Retry classifier</button></section>;
  if (!status) return <section role="status">Loading volatility classifier…</section>;
  const explanation = result && (target === 'High' ? result.high_explanation : result.predicted_explanation);
  const compatible = !portfolio || (portfolio.model_compatible && portfolio.snapshot_date_compatible);
  return <section aria-labelledby="classifier-title">
    <div className="classifier-heading"><h2 id="classifier-title">Predicted 20-day volatility tier</h2><span className="status">Experimental</span></div>
    <p>{status.model_name} · as of {status.as_of} · uncalibrated probabilities</p>
    <p className="note">Annualized forward-volatility cutoffs are {percent(status.annualized_volatility_cutoffs[0])} and {percent(status.annualized_volatility_cutoffs[1])}.
      The tiers are relative to the training distribution. {portfolio ? 'This estimate uses the applied portfolio weights.' : 'This prototype uses the weights entered below.'}</p>
    <p className="note">Training feature dates {status.training_feature_start} through {status.training_feature_end}.
      Labels are realized through {status.label_data_through}.</p>
    <form onSubmit={e => { e.preventDefault(); void classify(); }}>
      {!portfolio && <fieldset><legend>Classifier weights (%) · total 100%</legend><div className="position-inputs">
        {status.assets.map(asset => <label key={asset}>{asset} weight (%)
          <input type="number" min="0" max="100" step="any" required value={weights[asset] ?? ''}
            onChange={e => { setWeights({ ...weights, [asset]: e.target.value }); invalidate(); }}/>
        </label>)}
      </div></fieldset>}
      <button type="submit" disabled={loading || !compatible}>{loading ? 'Classifying…' : 'Classify volatility'}</button>
    </form>
    {!compatible && <p role="status">Classification and allocation are unavailable for this complete portfolio at its valuation date.
      No holdings are removed or renormalized. Review the portfolio coverage warnings above.</p>}
    {error && <p role="alert">{error}</p>}
    {result && explanation && <div data-testid="classification-result" aria-live="polite">
      <div className="classification-result"><strong>{result.tier}</strong><div>
        {Object.entries(result.probabilities).map(([tier, probability]) => <p key={tier}>{tier} <b>{percent(probability)}</b></p>)}
      </div></div>
      <label htmlFor="explanation-class">Explain class</label><select id="explanation-class" value={target} onChange={e => setTarget(e.target.value as 'predicted' | 'High')}>
        <option value="predicted">Predicted tier ({result.tier})</option><option value="High">High</option>
      </select>
      <h3 className="shap-heading">SHAP explanation · {explanation.class_name}</h3>
      <p>{explanation.narrative}</p>
      <p className="note">Raw class margin (logit units). Positive contributions raise this class score, and negative contributions lower it.
        Probabilities use softmax across all class scores.</p>
      <Waterfall explanation={explanation}/>
      <details><summary>Feature values and additive check</summary><table><thead><tr><th scope="col">Feature</th><th scope="col">Value</th><th scope="col">SHAP raw margin</th></tr></thead>
        <tbody>{explanation.contributions.map(row => <tr key={row.feature}><th scope="row">{row.label}</th><td>{row.value.toFixed(4)}</td><td>{signed(row.contribution)}</td></tr>)}</tbody></table>
        <p className="note">Baseline + contributions = {explanation.raw_score.toFixed(6)}. Additivity error {explanation.additivity_error.toExponential(2)}.</p>
      </details>
      {global && <details><summary>Global importance · descriptive training sample</summary><p className="note">{global.sample_rows} sampled training rows. Mean absolute SHAP in raw-margin units.</p>
        <table><tbody>{[...global.classes[explanation.class_name]].sort((a, b) => b.mean_absolute_shap - a.mean_absolute_shap).map(row =>
          <tr key={row.feature}><th scope="row">{row.label}</th><td>{row.mean_absolute_shap.toFixed(4)}</td></tr>)}</tbody></table>
      </details>}
    </div>}
    {compatible && <RebalancingTools weights={weights} asOf={status.as_of} portfolioValue={portfolio?.value_inr ?? undefined}/>}
    <CalibrationResearch key={JSON.stringify(weights) + JSON.stringify(headers)} weights={weights} compatible={compatible}/>
    <details><summary>Model limitations and provenance</summary><ul>{status.limitations.map(text => <li key={text}>{text}</li>)}</ul>
      <p className="note">Version {status.version}. Training labels realized through {status.label_data_through}.</p></details>
  </section>;
}

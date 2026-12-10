import { useEffect, useRef, useState } from 'react';
import type { components } from './api';
import { useGovernance } from './GovernanceContext';

type Options = components['schemas']['AllocationOptions'];
type Recommendation = components['schemas']['RecommendResponse'];
type Counterfactual = components['schemas']['CounterfactualResponse'];
const percent = (value: number | null | undefined) => value == null ? 'Unavailable' :
  new Intl.NumberFormat('en-IN', { style: 'percent', maximumFractionDigits: 2 }).format(value);
const money = (value: number | null | undefined) => value == null ? 'Unavailable' :
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(value);
const targetProbability = (probabilities: Record<string, number>, target: string) =>
  ['Low', 'Medium', 'High'].slice(0, ['Low', 'Medium', 'High'].indexOf(target) + 1)
    .reduce((sum, tier) => sum + probabilities[tier], 0);

export default function RebalancingTools({ weights, asOf, portfolioValue }: {
  weights: Record<string, string>; asOf: string; portfolioValue?: number;
}) {
  const { headers } = useGovernance();
  const [options, setOptions] = useState<Options>();
  const [optionsError, setOptionsError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [profile, setProfile] = useState('Medium');
  const [target, setTarget] = useState('');
  const [maxAsset, setMaxAsset] = useState('');
  const [maxSector, setMaxSector] = useState('');
  const [maxVol, setMaxVol] = useState('');
  const [maxTurnover, setMaxTurnover] = useState('30');
  const [value, setValue] = useState(String(portfolioValue ?? 1000000));
  const [cost, setCost] = useState('15');
  const [locked, setLocked] = useState<string[]>([]);
  const [recommendation, setRecommendation] = useState<{ key: string; data: Recommendation }>();
  const [counterfactual, setCounterfactual] = useState<{ key: string; data: Counterfactual }>();
  const [error, setError] = useState<{ key: string; message: string }>();
  const [pending, setPending] = useState<string>();
  const controller = useRef<AbortController>();
  const key = JSON.stringify([weights, asOf, profile, target, maxAsset, maxSector, maxVol, maxTurnover, value, cost, locked]);
  useEffect(() => {
    const request = new AbortController();
    fetch('/api/allocation/options', { signal: request.signal }).then(async response => {
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail?.message ?? 'Allocation settings could not load.');
      setOptions(data); setOptionsError('');
    }).catch(e => {
      if (!request.signal.aborted) setOptionsError(String(e));
    });
    return () => request.abort();
  }, [attempt]);
  useEffect(() => () => controller.current?.abort(), [key]);

  async function run(kind: 'recommend' | 'counterfactual') {
    controller.current?.abort();
    const request = new AbortController();
    controller.current = request;
    setPending(key); setError(undefined);
    try {
      const parsedWeights = Object.fromEntries(Object.entries(weights).map(([ticker, amount]) => [ticker, Number(amount) / 100]));
      if (Object.values(parsedWeights).some(w => !Number.isFinite(w) || w < 0) ||
        Math.abs(Object.values(parsedWeights).reduce((a, b) => a + b, 0) - 1) > 1e-8) {
        throw new Error('Enter classifier weights totaling 100% before rebalancing.');
      }
      const body = {
        weights: parsedWeights, as_of: asOf, locked_assets: locked,
        max_turnover: Number(maxTurnover) / 100, portfolio_value_inr: Number(value), cost_bps: Number(cost),
        ...(maxAsset !== '' ? { max_asset: Number(maxAsset) / 100 } : {}),
        ...(maxSector !== '' ? { max_sector: Number(maxSector) / 100 } : {}),
        ...(maxVol !== '' ? { max_volatility: Number(maxVol) / 100 } : {}),
        ...(kind === 'recommend' ? { profile } : { target_tier: target || null }),
      };
      const response = await fetch('/api/portfolio/' + kind, {
        method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, signal: request.signal,
        body: JSON.stringify(body),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(Array.isArray(data.detail) ? data.detail.map((r: { msg: string }) => r.msg).join(' ') :
        data.detail?.message ?? 'Rebalancing failed.');
      if (!request.signal.aborted) {
        if (kind === 'recommend') setRecommendation({ key, data });
        else setCounterfactual({ key, data });
      }
    } catch (e) {
      if (!request.signal.aborted) setError({ key, message: e instanceof Error ? e.message : String(e) });
    } finally {
      if (!request.signal.aborted) setPending(undefined);
    }
  }

  const rec = recommendation?.key === key ? recommendation.data : undefined;
  const cf = counterfactual?.key === key ? counterfactual.data : undefined;
  if (optionsError) return <article role="alert"><h3>Allocation tools unavailable</h3><p>{optionsError}</p>
    <button onClick={() => { setOptionsError(''); setAttempt(n => n + 1); }}>Retry allocation settings</button></article>;
  if (!options) return <p role="status">Loading allocation constraints…</p>;
  return <article className="rebalancing" aria-labelledby="rebalance-heading">
    <h3 id="rebalance-heading">Allocation and counterfactual rebalancing</h3>
    <p className="note">Both tools use {portfolioValue == null ? 'the classifier weights above' : 'the applied portfolio weights and capital'}. Profile limits apply to optimizer recommendations.
      Counterfactual defaults follow the target tier. Optional overrides apply to both.</p>
    <form onSubmit={e => { e.preventDefault(); void run('recommend'); }}>
      <div className="control-grid">
        <label htmlFor="allocation-profile">Allocation profile</label><select id="allocation-profile" value={profile} onChange={e => setProfile(e.target.value)}>
          {Object.keys(options.profiles).map(name => <option key={name}>{name}</option>)}
        </select>
        <label htmlFor="counterfactual-target">Target volatility tier</label><select id="counterfactual-target" value={target} onChange={e => setTarget(e.target.value)}>
          <option value="">One tier lower</option><option>Low</option><option>Medium</option><option>High</option>
        </select>
        <label>Portfolio value (INR)<input type="number" required min="0.00000001" step="any" readOnly={portfolioValue != null} value={value} onChange={e => setValue(e.target.value)}/></label>
        <label>Maximum one-way turnover (%)<input type="number" required min="0" max="100" step="any" value={maxTurnover} onChange={e => setMaxTurnover(e.target.value)}/></label>
        <label>Cost per unit of turnover (bps)<input type="number" required min="0" max="1000" step="any" value={cost} onChange={e => setCost(e.target.value)}/></label>
        <label>Maximum asset weight override (%)<input type="number" min="0.01" max="100" step="any" placeholder="Use default" value={maxAsset} onChange={e => setMaxAsset(e.target.value)}/></label>
        <label>Maximum sector weight override (%)<input type="number" min="0.01" max="100" step="any" placeholder="Use default" value={maxSector} onChange={e => setMaxSector(e.target.value)}/></label>
        <label>Annualized volatility ceiling override (%)<input type="number" min="0.01" max="200" step="any" placeholder="Use default" value={maxVol} onChange={e => setMaxVol(e.target.value)}/></label>
      </div>
      <p className="note">Profile defaults {Object.entries(options.profiles).map(([name, limit]) =>
        name + ' — asset ' + percent(limit.max_asset) + ', sector ' + percent(limit.max_sector) + ', volatility ' + percent(limit.max_volatility)).join(' · ')}</p>
      <fieldset><legend>Locked holdings</legend><div className="lock-inputs">
        {options.assets.map(asset => <label key={asset}><input type="checkbox" checked={locked.includes(asset)}
          onChange={e => setLocked(e.target.checked ? [...locked, asset] : locked.filter(a => a !== asset))}/>Lock {asset}</label>)}
      </div></fieldset>
      <div className="action-row"><button type="submit" disabled={pending === key}>Compare allocations</button>
        <button type="button" disabled={pending === key} onClick={e => {
          if (e.currentTarget.form?.reportValidity()) void run('counterfactual');
        }}>{pending === key ? 'Calculating…' : 'Find rebalancing'}</button></div>
    </form>
    {error?.key === key && <p role="alert">{error.message}</p>}
    {rec && <div data-testid="allocation-result" aria-live="polite"><h3>Allocation comparison</h3>
      <p className="note">{rec.covariance_estimator} · {rec.estimation_sessions} completed sessions · {rec.as_of}</p>
      <div className="table-scroll"><table><thead><tr><th scope="col">Method</th><th scope="col">Status</th><th scope="col">Estimated volatility</th><th scope="col">Turnover</th><th scope="col">Cost</th></tr></thead>
        <tbody>{rec.allocations.map(row => <tr key={row.method}><th scope="row">{row.method.replaceAll('_', ' ')}</th>
          <td>{row.status.replaceAll('_', ' ')}</td><td>{percent(row.metrics?.estimated_volatility)}</td>
          <td>{percent(row.turnover)}</td><td>{money(row.cost_inr)}</td></tr>)}</tbody></table></div>
      {rec.allocations.map(row => <details key={row.method}><summary>{row.method.replaceAll('_', ' ')} weights and trade-offs</summary>
        <p>{row.message}</p>{row.weights && <table><tbody>{Object.entries(row.weights).map(([asset, weight]) =>
          <tr key={asset}><th scope="row">{asset}</th><td>{percent(weight)}</td></tr>)}</tbody></table>}
        {row.metrics && <p className="note">Trailing annualized return {percent(row.metrics.trailing_annualized_return)}.
          Historical daily CVaR {percent(row.metrics.historical_cvar)}.</p>}
      </details>)}
      <details><summary>Allocation assumptions</summary><ul>{rec.assumptions.map(text => <li key={text}>{text}</li>)}</ul></details>
    </div>}
    {cf && <div data-testid="counterfactual-result" aria-live="polite"><h3>{cf.found ? 'Qualifying rebalancing found' : 'Rebalancing not found'}</h3>
      <p>{cf.narrative}</p>{cf.failure_reason && <p>{cf.failure_reason}</p>}
      <dl className="result-totals">
        <div><dt>Before → after tier</dt><dd>{cf.before.tier} → {cf.after.tier}</dd></div>
        <div><dt>Target</dt><dd>{cf.target_tier}</dd></div>
        <div><dt>One-way turnover</dt><dd>{percent(cf.turnover)}</dd></div>
        <div><dt>Estimated INR cost</dt><dd>{money(cf.cost_inr)}</dd></div>
        <div><dt>Before P(target or lower)</dt><dd>{percent(targetProbability(cf.before.probabilities, cf.target_tier))}</dd></div>
        <div><dt>After P(target or lower)</dt><dd>{percent(targetProbability(cf.after.probabilities, cf.target_tier))}</dd></div>
      </dl>
      <p className="note">Final constraints {cf.constraints_satisfied ? 'satisfied' : 'unsatisfied'}.
        {' '}{cf.evaluated} candidates scored. {cf.timed_out ? 'Search time budget reached.' : 'Search finished within its budget.'}</p>
      <p className="note">Applied caps — asset {percent(cf.constraints.max_asset)}, sector {percent(cf.constraints.max_sector)},
        estimated volatility {percent(cf.constraints.max_volatility)}.</p>
      {cf.warning && <p role="status">{cf.warning}</p>}
      {cf.net_trades.length ? <table><thead><tr><th scope="col">Net trade</th><th scope="col">Weight change</th><th scope="col">INR change</th></tr></thead>
        <tbody>{cf.net_trades.map(trade => <tr key={trade.asset}><th scope="row">{trade.asset}</th>
          <td>{percent(trade.weight_change)}</td><td>{money(trade.amount_inr)}</td></tr>)}</tbody></table> : <p>No net trades.</p>}
      <p className="note">Change in trailing annualized return {(100 * (cf.after_metrics.trailing_annualized_return - cf.before_metrics.trailing_annualized_return)).toFixed(2)} percentage points.
        This comparison is backward-looking.</p>
      <table><thead><tr><th scope="col">Historical / estimated metric</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
        <tbody>{[
          ['estimated_volatility', 'Shrunk covariance volatility'],
          ['trailing_realized_volatility', 'Trailing realized volatility'],
          ['historical_cvar', 'Historical daily CVaR'],
          ['trailing_annualized_return', 'Trailing annualized return'],
        ].map(([metric, label]) => <tr key={metric}><th scope="row">{label}</th>
          <td>{percent(cf.before_metrics[metric])}</td><td>{percent(cf.after_metrics[metric])}</td></tr>)}</tbody></table>
      <details><summary>Resulting portfolio weights</summary><table><tbody>{Object.entries(cf.new_weights).map(([asset, weight]) =>
        <tr key={asset}><th scope="row">{asset}</th><td>{percent(weight)}</td></tr>)}</tbody></table></details>
      {cf.pareto.length > 0 && <details><summary>Examined turnover versus target probability</summary>
        <p className="note">Best target-or-lower probability examined at each turnover. Some states can violate final risk constraints.</p>
        <svg className="pareto-chart" viewBox="0 0 600 260" role="img" aria-label="Examined turnover versus target probability">
          <line x1="50" x2="550" y1="220" y2="220" stroke="#8ca498"/><line x1="50" x2="50" y1="20" y2="220" stroke="#8ca498"/>
          <polyline fill="none" stroke="#286c55" strokeWidth="2" points={cf.pareto.map(p =>
            (50 + 500 * p.turnover / Math.max(0.01, ...cf.pareto.map(point => point.turnover))) + ',' + (220 - 200 * p.probability)).join(' ')}/>
          <text x="50" y="245">0% turnover</text><text x="450" y="245">{percent(Math.max(0.01, ...cf.pareto.map(point => point.turnover)))} turnover</text>
          <text x="4" y="25">100%</text><text x="12" y="220">0%</text>
        </svg>
      </details>}
      <details><summary>High-class SHAP differences</summary><p className="note">After minus before in raw class-margin units.</p>
        <table><tbody>{Object.entries(cf.shap_high_diff).map(([feature, change]) =>
          <tr key={feature}><th scope="row">{feature}</th><td>{change.toFixed(4)}</td></tr>)}</tbody></table></details>
      <details><summary>Counterfactual assumptions</summary><ul>{cf.assumptions.map(text => <li key={text}>{text}</li>)}</ul></details>
    </div>}
  </article>;
}

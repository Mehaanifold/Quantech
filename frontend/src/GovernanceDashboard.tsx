import { useEffect, useRef, useState } from 'react';
import type { components } from './api';
import type { PortfolioSnapshot } from './PortfolioEntry';
import { useGovernance } from './GovernanceContext';

type Status = components['schemas']['GovernanceStatus'];
type Assessment = components['schemas']['GovernanceAssessment'];
const fmt = (v: number | null | undefined, percent = false) => v == null ? 'Unknown' :
  new Intl.NumberFormat('en-IN', { style: percent ? 'percent' : 'decimal', maximumFractionDigits: 3 }).format(v);

export default function GovernanceDashboard({ portfolio }: { portfolio?: PortfolioSnapshot }) {
  const governance = useGovernance();
  const { setMode, setProfile } = governance;
  const defaultsApplied = useRef(false);
  const [status, setStatus] = useState<Status>();
  const [error, setError] = useState('');
  const [reviewError, setReviewError] = useState('');
  const [review, setReview] = useState<{ key: string; data: Assessment }>();
  const [attempt, setAttempt] = useState(0);
  const [reviewAttempt, setReviewAttempt] = useState(0);
  const positions = portfolio?.positions_inr ?? status?.example_positions_inr;
  const asOf = portfolio?.as_of ?? status?.source_as_of;
  const reviewKey = JSON.stringify([positions, asOf, governance.key, status?.policy_sha256]);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/governance/status', { signal: controller.signal }).then(async r => {
      const data = await r.json(); if (!r.ok) throw new Error(data.detail?.message ?? 'Governance evidence could not load.');
      if (!defaultsApplied.current) {
        setMode(data.policy.default_mode); setProfile(data.policy.default_profile); defaultsApplied.current = true;
      }
      setStatus(data); setError('');
    }).catch(e => { if (!controller.signal.aborted) setError(String(e)); });
    return () => controller.abort();
  }, [attempt, setMode, setProfile]);
  useEffect(() => {
    if (!positions || !Object.keys(positions).length || !asOf) return;
    const controller = new AbortController();
    fetch('/api/portfolio/governance', { method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: controller.signal,
      body: JSON.stringify({ positions_inr: positions, as_of: asOf, selection: {
        mode: governance.mode, profile: governance.profile, require_production_model: governance.requireProduction,
        snapshot_id: portfolio?.snapshot_id ?? null,
      } }),
    }).then(async r => {
      const data = await r.json(); if (!r.ok) throw new Error(data.detail?.message ?? 'Portfolio governance could not complete.');
      setReview({ key: reviewKey, data }); setReviewError('');
    }).catch(e => { if (!controller.signal.aborted) setReviewError(String(e)); });
    return () => controller.abort();
  }, [positions, asOf, governance.mode, governance.profile, governance.requireProduction, portfolio?.snapshot_id, reviewKey, reviewAttempt]);
  if (error) return <section role="alert"><h2>Governance review unavailable</h2><p>{error}</p>
    <button onClick={() => { setError(''); setAttempt(n => n + 1); }}>Retry governance evidence</button></section>;
  if (!status) return <section><h2>Governance and model trust</h2><p role="status">Reviewing policy and evidence…</p></section>;
  const assessment = review?.key === reviewKey ? review.data : undefined;
  const findings = assessment?.findings ?? status.findings;
  const trust = status.model_trust;
  return <section className="governance-panel" data-testid="governance-panel" aria-labelledby="governance-title">
    <h2 id="governance-title">Governance and model trust</h2>
    <p className="context">Research only · {trust.production_approved ? 'Model metadata records production approval' : 'No production model approval'} ·
      probabilities {trust.calibration}. Exposure checks do not certify regulatory compliance or suitability.</p>
    <p>{portfolio ? 'Reviews the applied portfolio.' : 'Reviews an illustrative equal-value portfolio until you apply holdings above. Each API call checks its actual submitted portfolio.'}
      {' '}Server review {status.checked_on} ({status.timezone}) · snapshot {status.source_as_of ?? 'unavailable'} ·
      {' '}{status.source_age_calendar_days ?? 'unknown'} {status.source_age_calendar_days === 1 ? 'calendar day' : 'calendar days'} old.</p>
    <div className="control-grid">
      <label>Governance mode<select aria-label="Governance mode" value={governance.mode} onChange={e => governance.setMode(e.target.value as 'advisory' | 'enforce')}>
        <option value="advisory">Advisory · show findings</option><option value="enforce">Enforce · guard calculations and proposals</option>
      </select></label>
      <label>Exposure policy<select aria-label="Exposure policy" value={governance.profile} onChange={e => governance.setProfile(e.target.value as 'standard' | 'conservative')}>
        {Object.entries(status.policy.profiles).map(([id, p]) => <option key={id} value={id}>{p.label}</option>)}
      </select></label>
    </div>
    <label className="governance-toggle"><input type="checkbox" checked={governance.requireProduction}
      onChange={e => governance.setRequireProduction(e.target.checked)}/>Require production-approved classifier in enforce mode</label>
    <p className="note">Existing exposure breaches remain diagnosable. Enforce mode checks returned allocation candidates and blocks affected operations with missing/stale evidence.
      Changing controls clears previous analytical results. These controls are per-request research settings.</p>
    {reviewError && <div role="alert"><p>{reviewError}</p><button onClick={() => { setReviewError(''); setReviewAttempt(n => n + 1); }}>Retry portfolio governance</button></div>}
    {!assessment && !reviewError && <p role="status">Reviewing portfolio exposures…</p>}
    {assessment && <div data-testid="governance-assessment"><h3>Exposure status · {assessment.exposure_status.replaceAll('_', ' ')}</h3>
      <table><thead><tr><th scope="col">Measure</th><th scope="col">Actual</th><th scope="col">Limit</th><th scope="col">Result</th></tr></thead>
        <tbody>{assessment.exposure_checks.map(c => <tr key={c.name}><th scope="row">{c.name.replaceAll('_', ' ')}</th>
          <td>{fmt(c.actual, c.name !== 'hhi')}</td><td>{fmt(c.limit, c.name !== 'hhi')}</td><td>{c.passed == null ? 'Unknown' : c.passed ? 'Within limit' : 'Breached'}</td></tr>)}</tbody></table>
      <details><summary>Sector exposures and operation controls</summary>
        <p>Unmapped capital weight {fmt(assessment.unmapped_weight, true)}.</p>
        <div className="table-scroll"><table><thead><tr><th scope="col">Sector</th><th scope="col">Weight</th></tr></thead><tbody>
          {Object.entries(assessment.sector_weights).map(([s, w]) => <tr key={s}><th scope="row">{s.replaceAll('_', ' ')}</th><td>{fmt(w, true)}</td></tr>)}
        </tbody></table></div>
        <table><tbody>{Object.entries(assessment.operation_allowed).map(([op, allowed]) => <tr key={op}><th scope="row">{op}</th>
          <td>{allowed ? 'Request review allows calculation; outputs still checked' : 'Blocked in enforce mode'}</td></tr>)}</tbody></table>
      </details>
    </div>}
    <h3 className="research-subheading">Warnings and unresolved evidence</h3>
    <ul className="governance-findings">{findings.map(f => <li key={f.code} className={f.severity === 'error' ? 'governance-error' : ''}>
      <strong>{f.code.replaceAll('_', ' ')}</strong> · {f.message}
      {f.blocks_in_enforce && <small>Blocks affected operations in enforce mode: {f.affects.join(', ')}.</small>}
    </li>)}</ul>
    <h3>Model comparison evidence</h3>
    <p className="note">{trust.model_name ?? 'Model unavailable'} · features trained {trust.training_start ?? 'unknown'} through {trust.training_end ?? 'unknown'} ·
      labels through {trust.labels_through ?? 'unknown'}. Relative annualized volatility cutoffs {trust.volatility_cutoffs.map(v => fmt(v, true)).join(' / ')}.</p>
    <div className="table-scroll"><table><thead><tr><th scope="col">Model</th><th scope="col">Purged mean macro-F1</th><th scope="col">Fold standard deviation</th><th scope="col">Later holdout macro-F1</th></tr></thead>
      <tbody>{trust.comparisons.map(row => <tr key={row.model}><th scope="row">{row.model}</th><td>{fmt(row.purged_macro_f1)}</td>
        <td>{fmt(row.fold_std)}</td><td>{fmt(row.holdout_macro_f1)}</td></tr>)}</tbody></table></div>
    <p className="note">{trust.distinct_training_dates ?? 'Unknown'} distinct training dates · about {fmt(trust.approximate_label_episodes)} non-overlapping label episodes.
      Strategy evidence: {trust.backtest_windows ?? 'unknown'} windows, {trust.backtest_observations ?? 'unknown'} returns. These are different evaluations and do not establish profitability.</p>
    <details><summary>Data quality and source integrity</summary><ul>{status.unresolved_data_findings.map(f => <li key={f}>{f}</li>)}</ul>
      <div className="table-scroll"><table><thead><tr><th scope="col">Evidence</th><th scope="col">Integrity</th><th scope="col">Detail</th></tr></thead>
        <tbody>{status.evidence.map(e => <tr key={e.name}><th scope="row">{e.name}</th><td>{e.status}</td><td>{e.message}</td></tr>)}</tbody></table></div>
      <ul>{status.data_checks.map((c, i) => <li key={i}>{String(c.name)} · {String(c.status)} · {String(c.detail)}</li>)}</ul>
    </details>
    <details><summary>Policy provenance and scope</summary><p>Version {status.policy.version} · age limit {status.policy.max_source_age_calendar_days} calendar days.</p>
      <p>Dynamic allocation {status.policy.optional_extensions.dynamic_allocation ? 'enabled' : 'disabled'} · news {status.policy.optional_extensions.news ? 'enabled' : 'disabled'}.</p>
      <p className="hash">Policy SHA-256 {status.policy_sha256}<br/>Assessment {assessment?.assessment_id ?? 'unavailable'}</p>
      <ul>{status.assumptions.map(a => <li key={a}>{a}</li>)}</ul>
    </details>
  </section>;
}

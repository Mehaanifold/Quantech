import { useEffect, useRef, useState } from 'react';
import type { components } from './api';
import { useGovernance } from './GovernanceContext';

type Status = components['schemas']['CalibrationStatus'];
type Prediction = components['schemas']['CalibratedClassification'];
const percent = (value: number) => new Intl.NumberFormat('en-IN', { style: 'percent', maximumFractionDigits: 2 }).format(value);
const methodName = (value: string) => ({ identity: 'Uncalibrated', temperature: 'Temperature scaling', temperature_bias: 'Temperature and class bias' }[value] ?? value);

export default function CalibrationResearch({ weights, compatible }: { weights: Record<string, string>; compatible: boolean }) {
  const { headers } = useGovernance();
  const [status, setStatus] = useState<Status>();
  const [result, setResult] = useState<Prediction>();
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const pending = useRef<AbortController>();
  useEffect(() => {
    const controller = new AbortController();
    void fetch('/api/model/calibration', { signal: controller.signal }).then(async response => {
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail?.message ?? 'Calibration evidence unavailable.');
      setStatus(data); setError('');
    }).catch(e => { if (!controller.signal.aborted) setError(String(e)); });
    return () => { controller.abort(); pending.current?.abort(); };
  }, [attempt]);
  async function predict() {
    pending.current?.abort();
    const controller = new AbortController(); pending.current = controller;
    setBusy(true); setError(''); setResult(undefined);
    try {
      const body = Object.fromEntries(Object.entries(weights).map(([key, value]) => [key, Number(value) / 100]));
      if (Object.values(body).some(v => !Number.isFinite(v) || v < 0) || Math.abs(Object.values(body).reduce((a, b) => a + b, 0) - 1) > 1e-8) {
        throw new Error('Enter nonnegative weights totaling 100%.');
      }
      const response = await fetch('/api/portfolio/classify-calibrated', {
        method: 'POST', headers: { 'Content-Type': 'application/json', ...headers },
        body: JSON.stringify({ weights: body, as_of: status!.as_of }), signal: controller.signal,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail?.message ?? 'Calibrated classification could not run.');
      if (!controller.signal.aborted) setResult(data);
    } catch (e) { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : String(e)); }
    finally { if (!controller.signal.aborted) setBusy(false); }
  }
  return <section aria-labelledby="calibration-title">
    <h3 id="calibration-title">Calibration research and final evaluation</h3>
    {error && <p role="alert">{error}</p>}
    {!status && <button type="button" onClick={() => setAttempt(a => a + 1)}>Retry calibration evidence</button>}
    {status && <>
      <p>Research candidate: {status.model_name} · {methodName(status.calibration_method)} · as of {status.as_of}.</p>
      <p className="note">Selected by purged development log loss. This candidate has separate training cutoffs and probabilities.
        The Tree SHAP and counterfactual tools above retain their recorded prototype.</p>
      <p className="note">Candidate annualized cutoffs: {status.volatility_cutoffs.map(percent).join(' and ')}.
        Base features end {String(status.base_training.feature_end)}; calibration labels through {String(status.calibration_data.labels_through)}.</p>
      <details><summary>Measured probability validation</summary>
        <p>Equal-fold means from six chronological development folds. Lower log loss and Brier are better.</p>
        <div className="table-scroll"><table><thead><tr><th>Model / calibration</th><th>Log loss</th><th>Brier</th><th>Macro F1</th></tr></thead>
          <tbody>{status.comparison.map(row => <tr key={row.model + row.method}><th scope="row">{row.model} / {methodName(row.method)}</th>
            <td>{row.date_weighted_log_loss.toFixed(4)}</td><td>{row.date_weighted_brier.toFixed(4)}</td><td>{row.macro_f1.toFixed(4)}</td></tr>)}</tbody></table></div>
        <p>Later retrospective audit on previously inspected dates. These scores are not an untouched final test.</p>
        <table><thead><tr><th>Audit</th><th>Log loss</th><th>Brier</th><th>Macro F1</th></tr></thead><tbody>
          {[['Same base, uncalibrated', status.audit_identity], ['Calibrated', status.audit_calibrated]].map(([label, metrics]) => {
            const m = metrics as Status['audit_identity'];
            return <tr key={String(label)}><th scope="row">{String(label)}</th><td>{m.date_weighted_log_loss.toFixed(4)}</td><td>{m.date_weighted_brier.toFixed(4)}</td><td>{m.macro_f1.toFixed(4)}</td></tr>;
          })}</tbody></table>
        <p className="note">Development improvement did not establish reliable improvement on the reused audit period.
          Paired date-block uncertainty and reliability bins are retained in the research report.</p>
      </details>
      {status.final_evaluation.status === 'completed_prospective' ? <p data-testid="final-evaluation-status"><strong>Prospective final evaluation completed.</strong> Review the committed final result and its source/capture provenance. Production approval remains false.</p> :
      <p data-testid="final-evaluation-status"><strong>Untouched final evaluation: pending future labels.</strong> All existing labeled history was already used.
        The locked test needs {String(status.final_evaluation.required_feature_sessions)} new feature sessions after {String(status.final_evaluation.feature_dates_after)},
        plus 20 sessions for the final label. No final score is available.</p>}
      <button type="button" disabled={!compatible || busy} onClick={() => { void predict(); }}>Classify calibrated candidate</button>
      {busy && <p role="status">Classifying calibrated candidate…</p>}
      {result && <div data-testid="calibrated-classification">
        <h4>Calibrated candidate tier: {result.tier}</h4>
        <table><thead><tr><th>Volatility class</th><th>Same-base raw probability</th><th>Calibrated probability</th></tr></thead><tbody>
          {Object.entries(result.probabilities).map(([tier, probability]) => <tr key={tier}><th scope="row">{tier}</th>
            <td>{percent(result.uncalibrated_probabilities[tier])}</td><td>{percent(probability)}</td></tr>)}</tbody></table>
        <p className="note">{result.scope} Volatility-class probabilities are not probabilities of portfolio loss.</p>
      </div>}
    </>}
  </section>;
}

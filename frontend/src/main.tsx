import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import type { components } from './api';
import './style.css';
import PortfolioTools from './PortfolioTools';
import VolatilityClassifier from './VolatilityClassifier';
import BacktestDashboard from './BacktestDashboard';
import PortfolioEntry, { type PortfolioSnapshot } from './PortfolioEntry';
import CurrentPortfolioRisk from './CurrentPortfolioRisk';
import Phase8Research from './Phase8Research';
import GovernanceDashboard from './GovernanceDashboard';
import { GovernanceProvider, useGovernance } from './GovernanceContext';

type Report = components['schemas']['RiskReport'];
type Validation = components['schemas']['ValidationReport'];
type Metrics = components['schemas']['Metrics'];
type Benchmark = components['schemas']['BenchmarkMetrics'];

function useReport<T>(path: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch('/api' + path, { signal: controller.signal });
        const body = await response.json();
        if (!response.ok) throw new Error(body.detail?.message ?? 'The research report could not load.');
        setData(body); setError('');
      } catch (e) {
        if (!controller.signal.aborted) setError(e instanceof Error ? e.message : String(e));
      }
    }
    void load();
    return () => controller.abort();
  }, [path, attempt]);
  return { data, error, retry: () => { setError(''); setAttempt(v => v + 1); } };
}

function number(value: number | null | undefined, percent = false) {
  if (value == null) return 'Undefined';
  return new Intl.NumberFormat('en-IN', { style: percent ? 'percent' : 'decimal',
    maximumFractionDigits: 2 }).format(value);
}

const metricRows: [keyof Metrics, string, boolean][] = [
  ['annualized_return', 'Annualized return', true],
  ['annualized_volatility', 'Annualized volatility', true],
  ['max_drawdown', 'Maximum drawdown', true],
  ['sharpe', 'Sharpe ratio', false], ['sortino', 'Sortino ratio', false],
  ['calmar', 'Calmar ratio', false], ['historical_var', 'Historical daily VaR', true],
  ['historical_cvar', 'Historical daily CVaR', true], ['normal_var', 'Gaussian daily VaR', true],
  ['normal_cvar', 'Gaussian daily CVaR', true],
];
const benchmarkRows: [keyof Benchmark, string, boolean][] = [
  ['beta', 'Beta', false], ['jensen_alpha', 'Annualized Jensen alpha', true],
  ['tracking_error', 'Tracking error', true], ['information_ratio', 'Information ratio', false],
  ['up_capture', 'Up capture', true], ['down_capture', 'Down capture', true],
];

function RiskDashboard({ report }: { report: Report }) {
  const [selected, setSelected] = useState(-1);
  const windows = report.contiguous_window_reports;
  const index = selected < 0 || selected >= windows.length ? windows.length - 1 : selected;
  const window = windows[index];
  return <>
    <div className="report-heading">
      <div><h1>Portfolio risk</h1><p>Equal-weight research portfolio · buy and hold · INR</p></div>
      <label>Observation window
        <select value={index} onChange={e => setSelected(Number(e.target.value))}>
          {windows.map((w, i) => <option value={i} key={w.start}>{w.start} → {w.end}</option>)}
        </select>
      </label>
    </div>
    <p className="context">{window.observations.toLocaleString('en-IN')} daily observations.
      Each complete window starts at equal weight. Missing and quarantined prices split the history into separate windows.</p>
    {window.observations < 60 && <p className="context">This short window provides limited evidence. Annualized estimates can be sensitive to individual sessions.</p>}
    <div className="cards">
      {metricRows.slice(0, 3).map(([key, label, percent]) =>
        <article key={key}><h2>{label}</h2><strong>{number(window.portfolio[key], percent)}</strong></article>)}
    </div>
    <div className="columns">
      <section><h2>Risk and return</h2><table><tbody>
        {metricRows.slice(3).map(([key, label, percent]) => <tr key={key}><th scope="row">{label}</th>
          <td>{number(window.portfolio[key], percent)}</td></tr>)}
      </tbody></table><p className="note">Tail confidence {number(report.config.confidence, true)}.
        {' ' + report.normal_tail_caveat + '.'} Undefined ratios have a zero denominator or insufficient observations.</p></section>
      <section><h2>Against NIFTY 50</h2><table><tbody>
        {benchmarkRows.map(([key, label, percent]) => <tr key={key}><th scope="row">{label}</th>
          <td>{number(window.benchmark_comparison[key], percent)}</td></tr>)}
      </tbody></table><p className="note">NIFTY 50 is a price-index benchmark. Adjusted equity prices can include distributions.
        These results describe the selected historical window.</p></section>
    </div>
    <section><h2>Initial holdings</h2><div className="holdings">
      {Object.entries(report.weights).map(([ticker, weight]) => <div key={ticker}><span>{ticker}</span><strong>{number(weight, true)}</strong></div>)}
    </div><p className="note">Weights drift with returns. Annualization uses {report.config.annualization} sessions.
      The annual effective risk-free assumption is {number(report.config.risk_free_annual, true)}.</p></section>
    <details><summary>Snapshot provenance</summary>
      <p className="hash">Data {report.manifest_sha256}<br/>Quality policy {report.quality_policy_sha256}</p>
    </details>
  </>;
}

function AnalysisWorkspace({ portfolio }: { portfolio?: PortfolioSnapshot }) {
  const risk = useReport<Report>('/risk/report');
  const governance = useGovernance();
  return <div key={governance.key}>
    {portfolio ? <CurrentPortfolioRisk key={'risk-' + portfolio.portfolio_id} portfolio={portfolio}/> : risk.error ? <section role="alert"><h1>Risk report unavailable</h1><p>{risk.error}</p><button onClick={risk.retry}>Try again</button></section> :
      risk.data ? <RiskDashboard report={risk.data}/> : <p role="status">Loading reviewed risk metrics…</p>}
    <PortfolioTools key={'tools-' + (portfolio?.portfolio_id ?? 'example')} portfolio={portfolio}/>
    <VolatilityClassifier key={'classifier-' + (portfolio?.portfolio_id ?? 'example')} portfolio={portfolio}/>
    <Phase8Research key={'research-' + (portfolio?.portfolio_id ?? 'example')} portfolio={portfolio}/>
  </div>;
}

function App() {
  const validation = useReport<Validation>('/data/validation');
  const [portfolio, setPortfolio] = useState<PortfolioSnapshot>();
  return <GovernanceProvider portfolio={portfolio}><main>
    <header><a href="/">QUANTECH</a><span>Portfolio research · INR</span></header>
    <PortfolioEntry active={portfolio} onApply={setPortfolio}/>
    <GovernanceDashboard portfolio={portfolio}/>
    <AnalysisWorkspace portfolio={portfolio}/>
    <BacktestDashboard/>
    <section aria-labelledby="quality-title"><h2 id="quality-title">Data validation</h2>
      {validation.error ? <div role="alert"><p>{validation.error}</p><button onClick={validation.retry}>Retry validation</button></div> :
        validation.data ? <>
          <p>{validation.data.return_universe_ready ? 'The return universe passed validation.' : 'Research coverage has unresolved validation findings.'}</p>
          <div className="checks">{validation.data.checks.map(check => <article key={check.name}>
            <div><h3>{check.name}</h3><span className={'status ' + check.status}>{check.status}</span></div>
            <p>{check.detail}</p>
          </article>)}</div>
          <details><summary>Instrument validation evidence</summary><div className="table-scroll"><table>
            <thead><tr><th scope="col">Instrument</th><th scope="col">Price flags</th><th scope="col">Volume flags</th><th scope="col">Missing 2026 sessions</th></tr></thead>
            <tbody>{Object.entries(validation.data.instrument_checks).map(([ticker, check]) =>
              <tr key={ticker}><th scope="row">{ticker}</th><td>{check.invalid_price_dates.length}</td>
                <td>{check.invalid_volume_dates.length}</td><td>{check.nse_2026.missing_expected_dates.length}</td></tr>)}</tbody>
          </table></div></details>
          {validation.data.unresolved.length > 0 && <details><summary>Open source issues</summary>
            <ul>{validation.data.unresolved.map(issue => <li key={issue}>{issue}</li>)}</ul></details>}
        </> : <p role="status">Loading validation checks…</p>}
    </section>
    <footer>Decision-support research. Historical portfolio analysis.</footer>
  </main></GovernanceProvider>;
}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);

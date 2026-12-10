import { useEffect, useState } from 'react';
import type { components } from './api';

type Report = components['schemas']['BacktestReport'];
type Point = components['schemas']['BacktestPoint'];
const colors = ['#163c30', '#a36e19', '#4265a6', '#843e91', '#be473c', '#677b7c'];
const fmt = (v: number | null | undefined, percent = false) => v == null ? 'Unavailable' :
  new Intl.NumberFormat('en-IN', { style: percent ? 'percent' : 'decimal', maximumFractionDigits: 2 }).format(v);
const inr = (v: number) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(v);

function HistoryChart({ series, metric, percent }: {
  series: { label: string; path: Point[] }[];
  metric: 'growth' | 'drawdown' | 'rolling_beta' | 'rolling_alpha'; percent: boolean;
}) {
  const [cursor, setCursor] = useState(Math.max(0, (series[0]?.path.length ?? 1) - 1));
  const points = series[0]?.path ?? [];
  const position = Math.min(cursor, Math.max(0, points.length - 1));
  const values = series.flatMap(s => s.path.map(p => p[metric]).filter((v): v is number => v != null));
  if (!values.length) return <p>Rolling diagnostics need 60 completed test sessions. This window is too short.</p>;
  const low = Math.min(...values);
  const high = Math.max(...values);
  const span = Math.max(0.001, high - low);
  const x = (i: number) => 65 + i * 620 / Math.max(1, points.length - 1);
  const y = (v: number) => 235 - 200 * (v - low) / span;
  return <div className="backtest-chart">
    <div className="backtest-plot"><svg viewBox="0 0 740 280" role="img" aria-label={'Out-of-sample ' + metric.replaceAll('_', ' ')}>
      <line x1="65" x2="685" y1="235" y2="235" stroke="#8ca498"/>
      <text x="2" y="40">{fmt(high, percent)}</text><text x="2" y="235">{fmt(low, percent)}</text>
      {series.map((s, i) => <polyline key={s.label} fill="none" stroke={colors[i % colors.length]} strokeWidth="2"
        points={s.path.flatMap((p, j) => p[metric] == null ? [] : [x(j) + ',' + y(p[metric]!)]).join(' ')}/>)}
      <line x1={x(position)} x2={x(position)} y1="30" y2="235" stroke="#83998e" strokeDasharray="4 4"/>
      <text x="65" y="265">{points[0]?.date}</text><text x="600" y="265">{points.at(-1)?.date}</text>
    </svg></div>
    <label>Inspect test session<input aria-label="Inspect backtest session" type="range" min="0" max={points.length - 1}
      value={position} onChange={e => setCursor(Number(e.target.value))}/></label>
    <p>{points[position]?.date}</p>
    <ul className="chart-legend">{series.map((s, i) => <li key={s.label}>
      <span style={{ color: colors[i % colors.length] }}>●</span> {s.label} {fmt(s.path[position]?.[metric], percent)}
    </li>)}</ul>
  </div>;
}

export default function BacktestDashboard() {
  const [report, setReport] = useState<Report>();
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [windowId, setWindowId] = useState('');
  const [strategyId, setStrategyId] = useState('counterfactual');
  const [metric, setMetric] = useState<'growth' | 'drawdown'>('growth');
  const [rollingMetric, setRollingMetric] = useState<'rolling_beta' | 'rolling_alpha'>('rolling_beta');
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/backtest/report', { signal: controller.signal }).then(async response => {
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail?.message ?? 'Backtest evidence could not load.');
      setReport(body); setError('');
    }).catch(e => { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : String(e)); });
    return () => controller.abort();
  }, [attempt]);
  if (error) return <section role="alert"><h2>Backtest report unavailable</h2><p>{error}</p>
    <button onClick={() => { setError(''); setAttempt(n => n + 1); }}>Retry backtests</button></section>;
  if (!report) return <section><h2>Out-of-sample strategy comparison</h2><p role="status">Loading chronological backtest evidence…</p></section>;
  const window = report.episodes.find(e => e.id === windowId) ?? report.episodes[0];
  const strategy = window.results.find(r => r.strategy === strategyId) ?? window.results[0];
  return <section className="backtest-panel" aria-labelledby="backtest-heading" data-testid="backtest-dashboard">
    <h2 id="backtest-heading">Out-of-sample strategy comparison</h2>
    <p>Frozen historical research portfolios. Each window starts at equal weights and {inr(report.config.initial_capital_inr)}.
      The portfolio editor above does not change these results.</p>
    <p className="context">Retrospective evaluation with a current surviving universe and static sector groups.
      These windows are not an untouched final holdout. Missing data splits the history into independent windows.</p>
    <div className="control-grid">
      <label>Backtest window<select aria-label="Backtest window" value={window.id} onChange={e => setWindowId(e.target.value)}>
        {report.episodes.map(e => <option key={e.id} value={e.id}>{e.start} → {e.end} · {e.observations} sessions</option>)}
      </select></label>
      <label>Backtest chart<select aria-label="Backtest chart" value={metric} onChange={e => setMetric(e.target.value as typeof metric)}>
        <option value="growth">Growth of ₹100, net of fees</option><option value="drawdown">Drawdown, net of fees</option>
      </select></label>
    </div>
    <p className="note">Valuation starts {window.valuation_date}. {window.observations} test returns ·
      {' '}{fmt(window.effective_blocks)} blocks of {report.config.bootstrap_block_sessions} sessions.
      Signals every {report.config.rebalance_sessions} sessions execute at the next close.
      Fees {report.config.cost_bps} bps per unit of one-way turnover. NIFTY 50 is a cost-free price index.</p>
    {window.observations < 252 && <p className="context">This window is shorter than one trading year.
      Annualized figures extrapolate a short sample and are not return forecasts.</p>}
    <HistoryChart key={window.id + metric} series={window.results} metric={metric} percent={metric === 'drawdown'}/>
    <div className="table-scroll"><table><caption>Common-window results, net of fees</caption>
      <thead><tr><th scope="col">Strategy</th><th scope="col">Window return</th><th scope="col">Annualized return</th><th scope="col">Volatility</th>
        <th scope="col">Sharpe</th><th scope="col">Max drawdown</th><th scope="col">One-way turnover</th><th scope="col">Total INR fees</th></tr></thead>
      <tbody>{window.results.map(r => <tr key={r.strategy}><th scope="row">{r.label}</th>
        <td>{fmt((r.path.at(-1)?.growth ?? 100) / 100 - 1, true)}</td>
        <td>{fmt(r.metrics.annualized_return, true)}</td><td>{fmt(r.metrics.annualized_volatility, true)}</td>
        <td>{fmt(r.metrics.sharpe)}</td><td>{fmt(r.metrics.max_drawdown, true)}</td>
        <td>{fmt(r.total_turnover, true)}</td><td>{inr(r.total_cost_inr)}</td></tr>)}</tbody>
    </table></div>
    <div className="control-grid">
      <label>Inspect backtest strategy<select aria-label="Inspect backtest strategy" value={strategy.strategy} onChange={e => setStrategyId(e.target.value)}>
        {window.results.map(r => <option key={r.strategy} value={r.strategy}>{r.label}</option>)}
      </select></label>
      <label>Rolling diagnostic<select aria-label="Rolling diagnostic" value={rollingMetric} onChange={e => setRollingMetric(e.target.value as typeof rollingMetric)}>
        <option value="rolling_beta">60-session beta</option><option value="rolling_alpha">60-session annualized alpha</option>
      </select></label>
    </div>
    <h3>{strategy.label}</h3>
    <p>{strategy.executed_rebalances} executed rebalances · {strategy.held_or_failed_decisions} failed/rejected decisions held existing positions.
      Annualized turnover {fmt(strategy.annualized_turnover, true)}. Historical daily CVaR {fmt(strategy.metrics.historical_cvar, true)}.</p>
    <h3>95% paired block-bootstrap intervals</h3>
    <p className="note">Conditional on this short observed path. Model fitting and universe-selection uncertainty are excluded.
      These intervals do not establish strategy superiority.</p>
    <table><tbody>{Object.entries(strategy.intervals_95).map(([name, interval]) => <tr key={name}>
      <th scope="row">{name.replaceAll('_', ' ')}</th><td>{fmt(interval[0], true)} to {fmt(interval[1], true)}</td>
    </tr>)}</tbody></table>
    <HistoryChart key={window.id + strategy.strategy + rollingMetric} series={[strategy]} metric={rollingMetric} percent={rollingMetric === 'rolling_alpha'}/>
    <details><summary>Decision and execution audit</summary><div className="table-scroll"><table>
      <thead><tr><th scope="col">Signal close</th><th scope="col">Execution close</th><th scope="col">Outcome</th>
        <th scope="col">Turnover</th><th scope="col">Fees</th><th scope="col">Training label maturity</th><th scope="col">Embargo cutoff</th></tr></thead>
      <tbody>{strategy.events.map(e => <tr key={e.signal_date}><td>{e.signal_date}</td><td>{e.execution_date}</td>
        <td>{e.status.replaceAll('_', ' ')}</td><td>{fmt(e.turnover, true)}</td><td>{inr(e.cost_inr)}</td>
        <td>{String(e.details.label_data_through ?? 'No ML signal')}</td><td>{String(e.details.embargo_cutoff ?? 'No ML signal')}</td></tr>)}</tbody>
    </table></div></details>
    <details><summary>Coverage and excluded windows</summary>
      <p>{report.missing_return_sessions} sessions have missing common asset/benchmark returns. No gaps are filled or stitched.</p>
      <div className="table-scroll"><table><thead><tr><th scope="col">Complete block</th><th scope="col">Sessions</th><th scope="col">Eligibility</th></tr></thead>
        <tbody>{report.coverage.map(c => <tr key={c.start}><th scope="row">{c.start} → {c.end}</th><td>{c.complete_sessions}</td>
          <td>{c.included ? 'Included' : c.reason}</td></tr>)}</tbody></table></div>
    </details>
    <details><summary>Backtest protocol and limitations</summary><ul>{report.assumptions.map(a => <li key={a}>{a}</li>)}</ul>
      <p className="note">Snapshot {report.as_of} · Protocol {report.version}</p>
    </details>
  </section>;
}

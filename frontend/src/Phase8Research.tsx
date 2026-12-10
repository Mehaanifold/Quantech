import { useEffect, useRef, useState } from 'react';
import type { components } from './api';
import type { PortfolioSnapshot } from './PortfolioEntry';
import { useGovernance } from './GovernanceContext';

type Options = components['schemas']['Phase8Options'];
type Simulations = components['schemas']['SimulationResponse'];
type Replay = components['schemas']['ReplayResponse'];
type Regimes = components['schemas']['RegimeReport'];
const colors = ['#4265a6', '#286c55'];
const stateColors = ['#286c55', '#b17b16', '#b04a38'];
const fmt = (value: number | null | undefined, percent = false) => value == null ? 'Unavailable' :
  new Intl.NumberFormat('en-IN', { style: percent ? 'percent' : 'decimal', maximumFractionDigits: 2 }).format(value);
const money = (value: number | null | undefined) => value == null ? 'Unavailable' :
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(value);
const compact = (value: number) => new Intl.NumberFormat('en-IN', { notation: 'compact', maximumFractionDigits: 1 }).format(value);

function SimulationChart({ data }: { data: Simulations }) {
  const values = data.results.flatMap(r => r.fan.flatMap(p => [p.p05, p.p95]));
  const min = Math.min(...values), span = Math.max(1, Math.max(...values) - min);
  const horizon = data.results[0].horizon_sessions;
  const x = (session: number) => 75 + 600 * session / horizon;
  const y = (value: number) => 225 - 190 * (value - min) / span;
  return <><div className="research-plot"><svg viewBox="0 0 740 270" role="img" aria-label="Simulated pointwise INR percentile bands">
    <text x="2" y="35">{compact(min + span)}</text><text x="2" y="225">{compact(min)}</text>
    {data.results.map((result, i) => <g key={result.method}>
      <polygon fill={colors[i]} fillOpacity=".1" points={[
        ...result.fan.map(p => x(p.session) + ',' + y(p.p05)),
        ...[...result.fan].reverse().map(p => x(p.session) + ',' + y(p.p95)),
      ].join(' ')}/>
      <polyline fill="none" stroke={colors[i]} strokeWidth="2" points={result.fan.map(p => x(p.session) + ',' + y(p.median)).join(' ')}/>
    </g>)}
    <text x="75" y="255">Initial capital</text><text x="535" y="255">{horizon} trading sessions</text>
  </svg></div><ul className="chart-legend">{data.results.map((r, i) => <li key={r.method}>
    <span style={{ color: colors[i] }}>●</span> {r.method.replaceAll('_', ' ')} · median and 5–95% pointwise band
  </li>)}</ul></>;
}

function ReplayChart({ data }: { data: Replay }) {
  const values = data.path.flatMap(p => [p.growth, p.benchmark_growth]);
  const min = Math.min(...values), span = Math.max(1, Math.max(...values) - min);
  const x = (index: number) => 65 + 610 * index / Math.max(1, data.path.length - 1);
  const y = (value: number) => 220 - 185 * (value - min) / span;
  return <div className="research-plot"><svg viewBox="0 0 740 270" role="img" aria-label="Historical event replay growth of 100">
    <text x="2" y="35">{fmt(min + span)}</text><text x="2" y="220">{fmt(min)}</text>
    <polyline fill="none" stroke="#286c55" strokeWidth="2" points={data.path.map((p, i) => x(i) + ',' + y(p.growth)).join(' ')}/>
    <polyline fill="none" stroke="#4265a6" strokeWidth="2" points={data.path.map((p, i) => x(i) + ',' + y(p.benchmark_growth)).join(' ')}/>
    <text x="65" y="255">{data.start}</text><text x="595" y="255">{data.end}</text>
  </svg></div>;
}

function MarketRegimes({ data }: { data: Regimes }) {
  const [cursor, setCursor] = useState(data.points.length - 1);
  const point = data.points[Math.min(cursor, data.points.length - 1)];
  const fit = data.fits.find(f => f.id === point.fit_id);
  const x = (index: number) => 60 + 620 * index / Math.max(1, data.points.length - 1);
  function path(state: string) {
    let pen = false;
    return data.points.map((p, i) => {
      if (!p.probabilities) { pen = false; return ''; }
      const segment = (pen ? 'L' : 'M') + x(i) + ',' + (220 - 180 * p.probabilities[state]);
      pen = true; return segment;
    }).join(' ');
  }
  return <div data-testid="regime-result"><h3>Market regime · {point.state ?? 'Unavailable'}</h3>
    <p>{point.date} · {point.method.replaceAll('_', ' ')} · India VIX {fmt(point.vix)} · trailing market volatility {fmt(point.trailing_volatility, true)}</p>
    <p className="note">Market-only diagnostic, independent of portfolio weights. HMM state probabilities are uncalibrated.
      A rule fallback has one-hot rule outputs instead of model confidence.</p>
    <div className="research-plot"><svg viewBox="0 0 740 270" role="img" aria-label="Forward-filtered market state probabilities">
      <text x="4" y="40">100%</text><text x="15" y="220">0%</text>
      {data.states.map((state, i) => <path key={state} d={path(state)} fill="none" stroke={stateColors[i]} strokeWidth="2"/>)}
      <line x1={x(cursor)} x2={x(cursor)} y1="30" y2="225" stroke="#8ca498" strokeDasharray="4 4"/>
      <text x="60" y="255">{data.points[0].date}</text><text x="595" y="255">{data.points.at(-1)?.date}</text>
    </svg></div>
    <label>Inspect market regime session<input type="range" min="0" max={data.points.length - 1} value={cursor}
      onChange={e => setCursor(Number(e.target.value))}/></label>
    <ul className="chart-legend">{data.states.map((state, i) => <li key={state}><span style={{ color: stateColors[i] }}>●</span>
      {' '}{state} {fmt(point.probabilities?.[state], true)}</li>)}</ul>
    <p className="note">Training through {fit?.train_end ?? 'Unavailable'} · {fit?.training_observations} observations ·
      {' '}{fit?.training_sequences} separate sequences. {point.method === 'unavailable' ? 'Current market features are incomplete.' : fit?.reason ?? 'HMM fit converged.'}</p>
    <details><summary>Regime method and provenance</summary><ul>{data.assumptions.map(a => <li key={a}>{a}</li>)}</ul>
      <div className="table-scroll"><table><thead><tr><th scope="col">Prediction block</th><th scope="col">Training end</th><th scope="col">Method</th><th scope="col">Reason / iterations</th></tr></thead>
        <tbody>{data.fits.map(f => <tr key={f.id}><td>{f.signal_start}</td><td>{f.train_end}</td><td>{f.method.replaceAll('_', ' ')}</td>
          <td>{f.reason ?? String(f.iterations) + ' iterations'}</td></tr>)}</tbody></table></div>
    </details>
  </div>;
}

export default function Phase8Research({ portfolio }: { portfolio?: PortfolioSnapshot }) {
  const { headers } = useGovernance();
  const [options, setOptions] = useState<Options>();
  const [optionsError, setOptionsError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [horizon, setHorizon] = useState('20');
  const [paths, setPaths] = useState('2000');
  const [block, setBlock] = useState('5');
  const [lookback, setLookback] = useState('252');
  const [seed, setSeed] = useState('42');
  const [target, setTarget] = useState('5');
  const [drift, setDrift] = useState('zero_log');
  const [method, setMethod] = useState('both');
  const [event, setEvent] = useState('covid_crash_2020');
  const [simulation, setSimulation] = useState<{ key: string; data: Simulations }>();
  const [replay, setReplay] = useState<{ key: string; data: Replay }>();
  const [simulationError, setSimulationError] = useState<{ key: string; message: string }>();
  const [replayError, setReplayError] = useState<{ key: string; message: string }>();
  const [pendingSimulation, setPendingSimulation] = useState<string>();
  const [pendingReplay, setPendingReplay] = useState<string>();
  const [regimes, setRegimes] = useState<Regimes>();
  const [regimeError, setRegimeError] = useState('');
  const [regimeAttempt, setRegimeAttempt] = useState(0);
  const simController = useRef<AbortController>();
  const replayController = useRef<AbortController>();
  const positions = portfolio?.positions_inr ?? options?.example_positions_inr;
  const asOf = portfolio?.as_of ?? options?.as_of;
  const simulationKey = JSON.stringify([positions, asOf, horizon, paths, block, lookback, seed, target, drift, method]);
  const replayKey = JSON.stringify([positions, asOf, event]);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/research/options', { signal: controller.signal }).then(async r => {
      const body = await r.json(); if (!r.ok) throw new Error(body.detail?.message ?? 'Research inputs could not load.');
      setOptions(body); setOptionsError('');
    }).catch(e => { if (!controller.signal.aborted) setOptionsError(String(e)); });
    return () => controller.abort();
  }, [attempt]);
  useEffect(() => () => simController.current?.abort(), [simulationKey]);
  useEffect(() => () => replayController.current?.abort(), [replayKey]);
  useEffect(() => {
    if (!asOf) return;
    const controller = new AbortController();
    fetch('/api/market/regimes?as_of=' + asOf, { signal: controller.signal }).then(async r => {
      const body = await r.json(); if (!r.ok) throw new Error(body.detail?.message ?? 'Market regimes could not load.');
      setRegimes(body); setRegimeError('');
    }).catch(e => { if (!controller.signal.aborted) setRegimeError(String(e)); });
    return () => controller.abort();
  }, [asOf, regimeAttempt]);

  async function run(kind: 'simulation' | 'replay') {
    if (!positions || !asOf) return;
    const controller = new AbortController();
    const key = kind === 'simulation' ? simulationKey : replayKey;
    if (kind === 'simulation') { simController.current?.abort(); simController.current = controller; setPendingSimulation(key); setSimulationError(undefined); setSimulation(undefined); }
    else { replayController.current?.abort(); replayController.current = controller; setPendingReplay(key); setReplayError(undefined); setReplay(undefined); }
    try {
      const body = { positions_inr: positions, as_of: asOf, ...(kind === 'simulation' ? {
        method, horizon: Number(horizon), paths: Number(paths), block: Number(block), lookback: Number(lookback),
        seed: Number(seed), drift, target_return: Number(target) / 100,
      } : { event_id: event }) };
      const response = await fetch('/api/portfolio/' + (kind === 'simulation' ? 'simulate' : 'replay'), {
        method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body), signal: controller.signal,
      });
      const data = await response.json();
      if (!response.ok) throw new Error(Array.isArray(data.detail) ? data.detail.map((e: { msg: string }) => e.msg).join(' ') : data.detail?.message ?? 'Research calculation failed.');
      if (!controller.signal.aborted) {
        if (kind === 'simulation') setSimulation({ key, data }); else setReplay({ key, data });
      }
    } catch (e) {
      if (!controller.signal.aborted) {
        const failure = { key, message: String(e) };
        if (kind === 'simulation') setSimulationError(failure); else setReplayError(failure);
      }
    } finally {
      if (!controller.signal.aborted) { if (kind === 'simulation') setPendingSimulation(undefined); else setPendingReplay(undefined); }
    }
  }
  const sim = simulation?.key === simulationKey ? simulation.data : undefined;
  const replayData = replay?.key === replayKey ? replay.data : undefined;
  if (optionsError) return <section role="alert"><h2>Simulation and replay unavailable</h2><p>{optionsError}</p>
    <button onClick={() => { setOptionsError(''); setAttempt(n => n + 1); }}>Retry research inputs</button></section>;
  if (!options) return <section><h2>Simulation, historical stress and regimes</h2><p role="status">Loading reviewed research inputs…</p></section>;
  const unsupported = Object.keys(positions ?? {}).filter(a => !options.eligible_assets.includes(a));
  return <section className="phase8-research" data-testid="phase8-research" aria-labelledby="phase8-title">
    <h2 id="phase8-title">Simulation, historical stress and regimes</h2>
    <p>{portfolio ? 'Uses the applied portfolio positions and valuation date.' : 'Illustrative equal-value eleven-asset portfolio. Apply holdings above to use your own portfolio.'}
      {' '}{asOf} · {money(Object.values(positions ?? {}).reduce((a, b) => a + b, 0))}</p>
    <p className="context">Simulation draws a conditional distribution. Historical replay uses recorded prices.
      Direct sector shocks in the earlier panel use hypothetical inputs. Market regimes describe the benchmark and do not change allocations.</p>
    <h3>Seeded portfolio simulation</h3>
    {unsupported.length > 0 && <p role="status">Simulation lacks verified prices for {unsupported.join(', ')}. The complete portfolio is retained and no sleeve is dropped.</p>}
    <form onSubmit={e => { e.preventDefault(); void run('simulation'); }}>
      <div className="control-grid">
        <label>Simulation method<select aria-label="Simulation method" value={method} onChange={e => setMethod(e.target.value)}>
          <option value="both">Compare Gaussian and block bootstrap</option><option value="gaussian">Shrunk log-Gaussian</option><option value="block_bootstrap">Historical moving blocks</option>
        </select></label>
        <label>Simulation drift<select aria-label="Simulation drift" value={drift} onChange={e => setDrift(e.target.value)}>
          <option value="zero_log">Zero mean log-return</option><option value="historical_log">Historical sample log-return mean</option>
        </select></label>
        <label>Horizon (sessions)<input type="number" required min="1" max="252" value={horizon} onChange={e => setHorizon(e.target.value)}/></label>
        <label>Simulation paths<input type="number" required min="100" max="5000" value={paths} onChange={e => setPaths(e.target.value)}/></label>
        <label>Estimation sessions<input type="number" required min="60" max="756" value={lookback} onChange={e => setLookback(e.target.value)}/></label>
        <label>Bootstrap block (sessions)<input type="number" required min="1" max="60" value={block} onChange={e => setBlock(e.target.value)}/></label>
        <label>Simulation seed<input type="number" required min="0" max="4294967295" value={seed} onChange={e => setSeed(e.target.value)}/></label>
        <label>Terminal return target (%)<input type="number" required min="-100" max="200" step="any" value={target} onChange={e => setTarget(e.target.value)}/></label>
      </div>
      <p className="note">Initial weights buy and hold. Maximum {options.maximum_path_sessions.toLocaleString('en-IN')} path-sessions per method.
        Zero-log drift does not imply zero expected arithmetic return. Historical means are estimation inputs and are not approved forecasts.</p>
      <button type="submit" disabled={pendingSimulation === simulationKey || unsupported.length > 0}>{pendingSimulation === simulationKey ? 'Simulating…' : 'Run simulations'}</button>
    </form>
    {simulationError?.key === simulationKey && <p role="alert">{simulationError.message}</p>}
    {sim && <div data-testid="simulation-result" aria-live="polite"><SimulationChart data={sim}/>
      <p>Fit through {sim.as_of}. Terminal signed-loss VaR/CVaR refer to {sim.results[0].horizon_sessions} sessions and are not annualized.</p>
      <div className="table-scroll"><table><thead><tr><th scope="col">Generator</th><th scope="col">P(loss)</th><th scope="col">P(target)</th><th scope="col">Terminal VaR 95%</th><th scope="col">Terminal CVaR 95%</th><th scope="col">INR CVaR</th></tr></thead>
        <tbody>{sim.results.map(r => <tr key={r.method}><th scope="row">{r.method.replaceAll('_', ' ')}</th><td>{fmt(r.probability_loss, true)}</td>
          <td>{fmt(r.probability_target, true)}</td><td>{fmt(r.terminal_var_95, true)}</td><td>{fmt(r.terminal_cvar_95, true)}</td><td>{money(r.terminal_cvar_inr)}</td></tr>)}</tbody></table></div>
      {sim.results.map(r => <details key={r.method}><summary>{r.method.replaceAll('_', ' ')} sampling and path diagnostics</summary>
        <p>{r.paths} paths · seed {r.seed} · {r.fit_sessions} estimation sessions from {r.fit_start} to {r.fit_end}.</p>
        <p>Loss frequency 95% sampling interval {fmt(r.loss_frequency_interval_95[0], true)} to {fmt(r.loss_frequency_interval_95[1], true)}.
          Target frequency interval {fmt(r.target_frequency_interval_95[0], true)} to {fmt(r.target_frequency_interval_95[1], true)}.</p>
        <p>Mean terminal return {fmt(r.mean_terminal_return, true)} · median {fmt(r.median_terminal_return, true)} ·
          median path maximum drawdown {fmt(r.median_max_drawdown, true)} · 95th percentile maximum drawdown {fmt(r.p95_max_drawdown, true)}.</p>
      </details>)}
      <details><summary>Simulation assumptions</summary><ul>{sim.assumptions.map(a => <li key={a}>{a}</li>)}</ul></details>
    </div>}
    <h3 className="research-subheading">Historical event replay</h3>
    <form onSubmit={e => { e.preventDefault(); void run('replay'); }}>
      <label>Historical event<select aria-label="Historical event" value={event} onChange={e => setEvent(e.target.value)}>
        {options.events.map(e => <option key={e.id} value={e.id}>{e.label} · {e.start} → {e.end}{e.endpoints_covered ? '' : ' · outside cached endpoints'}</option>)}
      </select></label>
      <p className="note">Projects the supplied current weight mix and capital into an exact historical window.
        It does not reconstruct your transactions. Missing prices produce an unavailable result.</p>
      <button type="submit" disabled={pendingReplay === replayKey}>{pendingReplay === replayKey ? 'Replaying…' : 'Replay historical event'}</button>
    </form>
    {replayError?.key === replayKey && <p role="alert">{replayError.message}</p>}
    {replayData && <div data-testid="replay-result" aria-live="polite"><h3>{replayData.status === 'available' ? replayData.label : 'Historical event unavailable'}</h3>
      {replayData.status === 'unavailable' ? <p>{replayData.reason}</p> : <>
        <dl className="result-totals"><div><dt>Portfolio event return</dt><dd>{fmt(replayData.portfolio_return, true)}</dd></div>
          <div><dt>Hypothetical INR P&amp;L</dt><dd>{money(replayData.pnl_inr)}</dd></div><div><dt>Repriced portfolio value</dt><dd>{money(replayData.post_value_inr)}</dd></div>
          <div><dt>NIFTY 50 price-index return</dt><dd>{fmt(replayData.benchmark_return, true)}</dd></div></dl>
        <ReplayChart data={replayData}/><p className="note">Green: supplied portfolio · blue: NIFTY 50 · both start at 100.</p>
        <div className="table-scroll"><table><thead><tr><th scope="col">Holding</th><th scope="col">Event INR P&amp;L</th><th scope="col">Repriced INR value</th></tr></thead>
          <tbody>{Object.entries(replayData.holding_pnl_inr).map(([asset, pnl]) => <tr key={asset}><th scope="row">{asset}</th><td>{money(pnl)}</td><td>{money(replayData.repriced_positions_inr[asset])}</td></tr>)}</tbody></table></div>
      </>}
      <details><summary>Replay assumptions</summary><ul>{replayData.assumptions.map(a => <li key={a}>{a}</li>)}</ul></details>
    </div>}
    <h3 className="research-subheading">Filtered market regime</h3>
    {regimeError ? <div role="alert"><p>{regimeError}</p><button onClick={() => { setRegimeError(''); setRegimeAttempt(n => n + 1); }}>Retry market regimes</button></div> :
      regimes ? <MarketRegimes key={regimes.as_of} data={regimes}/> : <p role="status">Loading past-fitted market regimes…</p>}
  </section>;
}

import { useEffect, useRef, useState } from 'react';
import type { components } from './api';
import type { PortfolioSnapshot } from './PortfolioEntry';
import { useGovernance } from './GovernanceContext';

type Options = components['schemas']['ToolOptions'];
type Liquidity = components['schemas']['LiquidityResponse'];
type Stress = components['schemas']['StressResponse'];

const money = (value: number | null | undefined) => value == null ? 'Unknown' :
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(value);
const percent = (value: number | null) => value == null ? 'Unknown' :
  new Intl.NumberFormat('en-IN', { style: 'percent', maximumFractionDigits: 2 }).format(value);

async function post<T>(path: string, body: unknown, signal: AbortSignal, headers: Record<string, string>): Promise<T> {
  const response = await fetch('/api' + path, { method: 'POST',
    headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body), signal });
  const data = await response.json();
  if (!response.ok) {
    const detail = data.detail;
    throw new Error(Array.isArray(detail) ? detail.map(e => e.msg).join(' ') :
      detail?.message ?? 'The calculation could not complete.');
  }
  return data;
}

export default function PortfolioTools({ portfolio }: { portfolio?: PortfolioSnapshot }) {
  const { headers } = useGovernance();
  const [options, setOptions] = useState<Options>();
  const [optionsError, setOptionsError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [positions, setPositions] = useState<Record<string, string>>({});
  const [asOf, setAsOf] = useState('');
  const [participation, setParticipation] = useState('10');
  const [volume, setVolume] = useState('100');
  const [horizon, setHorizon] = useState('5');
  const [preset, setPreset] = useState('');
  const [shocks, setShocks] = useState<Record<string, string>>({});
  const [liquidity, setLiquidity] = useState<Liquidity>();
  const [stress, setStress] = useState<Stress>();
  const [liquidityError, setLiquidityError] = useState('');
  const [stressError, setStressError] = useState('');
  const [loadingLiquidity, setLoadingLiquidity] = useState(false);
  const [loadingStress, setLoadingStress] = useState(false);
  const liquidityController = useRef<AbortController>();
  const stressController = useRef<AbortController>();

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch('/api/portfolio/tools', { signal: controller.signal });
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail?.message ?? 'Tool settings could not load.');
        const settings = data as Options;
        setOptions(settings); setOptionsError('');
        setPositions(Object.fromEntries(settings.instruments.map(t =>
          [t, String(portfolio?.positions_inr[t] ?? (portfolio ? 0 : settings.example_positions_inr[t] ?? 0))])));
        setAsOf(portfolio?.as_of ?? settings.available_sessions[settings.available_sessions.length - 1]);
        setPreset(settings.scenarios[0].id);
        setShocks(Object.fromEntries(Object.keys(settings.sectors).map(s =>
          [s, String((settings.scenarios[0].shocks[s] ?? 0) * 100)])));
      } catch (error) {
        if (!controller.signal.aborted) setOptionsError(error instanceof Error ? error.message : String(error));
      }
    }
    void load();
    return () => {
      controller.abort();
      liquidityController.current?.abort();
      stressController.current?.abort();
    };
  }, [attempt, portfolio]);

  function resetLiquidity() {
    liquidityController.current?.abort();
    setLiquidity(undefined); setLiquidityError(''); setLoadingLiquidity(false);
  }
  function resetStress() {
    stressController.current?.abort();
    setStress(undefined); setStressError(''); setLoadingStress(false);
  }
  function readPositions() {
    const values = Object.fromEntries(Object.entries(positions).map(([ticker, value]) => [ticker, Number(value)]));
    if (Object.values(values).some(v => !Number.isFinite(v) || v < 0) ||
      !Number.isFinite(Object.values(values).reduce((a, b) => a + b, 0)) ||
      Object.values(values).reduce((a, b) => a + b, 0) <= 0) {
      throw new Error('Enter nonnegative INR amounts with a positive total.');
    }
    return Object.fromEntries(Object.entries(values).filter(([, value]) => value > 0));
  }
  async function calculateLiquidity() {
    resetLiquidity();
    const controller = new AbortController();
    liquidityController.current = controller;
    setLoadingLiquidity(true);
    try {
      const result = await post<Liquidity>('/portfolio/liquidity', {
        positions_inr: readPositions(), as_of: asOf, participation: Number(participation) / 100,
        volume_multiplier: Number(volume) / 100, horizon_days: Number(horizon),
      }, controller.signal, headers);
      if (!controller.signal.aborted) setLiquidity(result);
    } catch (error) {
      if (!controller.signal.aborted) setLiquidityError(error instanceof Error ? error.message : String(error));
    } finally {
      if (!controller.signal.aborted) setLoadingLiquidity(false);
    }
  }
  async function calculateStress() {
    resetStress();
    const controller = new AbortController();
    stressController.current = controller;
    setLoadingStress(true);
    try {
      const result = await post<Stress>('/stress/sectors', {
        positions_inr: readPositions(),
        shocks: Object.fromEntries(Object.entries(shocks).map(([key, value]) => [key, Number(value) / 100])),
      }, controller.signal, headers);
      if (!controller.signal.aborted) setStress(result);
    } catch (error) {
      if (!controller.signal.aborted) setStressError(error instanceof Error ? error.message : String(error));
    } finally {
      if (!controller.signal.aborted) setLoadingStress(false);
    }
  }

  if (optionsError) return <section role="alert"><h2>Portfolio tools unavailable</h2><p>{optionsError}</p>
    <button onClick={() => { setOptionsError(''); setAttempt(v => v + 1); }}>Retry tools</button></section>;
  if (!options) return <section role="status">Loading portfolio tools…</section>;
  const total = Object.values(positions).reduce((sum, value) => sum + Number(value || 0), 0);
  return <section className="portfolio-tools" aria-labelledby="tools-title">
    <h2 id="tools-title">Liquidity and sector stress</h2>
    <p>{portfolio ? 'Using the applied portfolio above. Edit and review it there to update every analysis tool.' :
      'Start with the example amounts below or enter your current INR holdings. Both tools use these positions. The historical risk report above uses its own equal-weight portfolio.'}</p>
    {!portfolio && <fieldset><legend>Your holdings · INR</legend><div className="position-inputs">
      {options.instruments.map(ticker => <label key={ticker}>{ticker}
        <input type="number" min="0" step="any" value={positions[ticker] ?? ''}
          onChange={e => { setPositions({ ...positions, [ticker]: e.target.value }); resetLiquidity(); resetStress(); }}/>
      </label>)}
    </div></fieldset>}
    <p className="portfolio-total">Portfolio value <strong>{Number.isFinite(total) ? money(total) : 'Check holding amounts'}</strong></p>
    <div className="tool-columns">
      <article className="tool-panel"><h3>Liquidity risk analyser</h3>
        <p className="note">Verified INR turnover covers {options.available_sessions[0]} through {options.available_sessions[options.available_sessions.length - 1]}.
          The estimate requires twenty completed sessions ending on the selected date.</p>
        <form onSubmit={e => { e.preventDefault(); void calculateLiquidity(); }}>
          <div className="control-grid">
            <label>Liquidity as-of date<input type="date" required readOnly={portfolio != null} value={asOf} onChange={e => { setAsOf(e.target.value); resetLiquidity(); }}/></label>
            <label>Daily participation (%)<input type="number" required min="0.01" max="100" step="any" value={participation} onChange={e => { setParticipation(e.target.value); resetLiquidity(); }}/></label>
            <label>Available trading volume (%)<input type="number" required min="0.01" max="100" step="any" value={volume} onChange={e => { setVolume(e.target.value); resetLiquidity(); }}/></label>
            <label>Liquidation horizon (sessions)<input type="number" required min="1" max="252" step="1" value={horizon} onChange={e => { setHorizon(e.target.value); resetLiquidity(); }}/></label>
          </div>
          <button type="submit" disabled={loadingLiquidity}>{loadingLiquidity ? 'Calculating capacity…' : 'Analyse liquidity'}</button>
        </form>
        {liquidityError && <p role="alert">{liquidityError}</p>}
        {liquidity && <div aria-live="polite" data-testid="liquidity-result">
          <dl className="result-totals">
            <div><dt>Sellable within {liquidity.horizon_days} sessions</dt><dd>{money(liquidity.estimated_sellable_inr)}</dd></div>
            <div><dt>Known unsold</dt><dd>{money(liquidity.known_unsold_inr)}</dd></div>
            <div><dt>Unknown liquidity</dt><dd>{money(liquidity.unknown_inr)}</dd></div>
            <div><dt>Verified coverage</dt><dd>{percent(liquidity.coverage_fraction)}</dd></div>
          </dl>
          <div className="table-scroll"><table><thead><tr><th scope="col">Holding</th><th scope="col">INR/day capacity</th><th scope="col">Exit sessions</th></tr></thead>
            <tbody>{Object.entries(liquidity.holdings).map(([ticker, row]) => <tr key={ticker}>
              <th scope="row">{ticker}{row.reason && <small>{row.reason}</small>}</th>
              <td>{money(row.daily_capacity_inr)}</td><td>{row.status === 'unknown' ? 'Unknown' : row.status === 'zero_capacity' ? 'Zero capacity' : row.days_to_exit}</td>
            </tr>)}</tbody></table></div>
          <p className="note">{liquidity.source}. {liquidity.as_of}. Concurrent liquidation at constant median turnover.</p>
          <details><summary>Liquidity assumptions</summary><ul>{liquidity.assumptions.map(text => <li key={text}>{text}</li>)}</ul></details>
        </div>}
      </article>
      <article className="tool-panel"><h3>Sector crash scenarios</h3>
        <p className="note">Hypothetical whole-share price shocks. Reliance uses the oil-and-gas scenario group.</p>
        <form onSubmit={e => { e.preventDefault(); void calculateStress(); }}>
          <label>Scenario preset<select value={preset} onChange={e => {
            const scenario = options.scenarios.find(s => s.id === e.target.value);
            setPreset(e.target.value);
            if (scenario) setShocks(Object.fromEntries(Object.keys(options.sectors).map(s => [s, String((scenario.shocks[s] ?? 0) * 100)])));
            resetStress();
          }}><option value="">Custom shocks</option>{options.scenarios.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}</select></label>
          <div className="control-grid shock-inputs">{Object.entries(options.sectors).map(([sector, label]) =>
            <label key={sector}>{label} shock (%)<input type="number" required min="-100" max="0" step="any"
              value={shocks[sector] ?? '0'} onChange={e => { setShocks({ ...shocks, [sector]: e.target.value }); setPreset(''); resetStress(); }}/></label>)}</div>
          <button type="submit" disabled={loadingStress}>{loadingStress ? 'Applying shocks…' : 'Run sector crash'}</button>
        </form>
        {stressError && <p role="alert">{stressError}</p>}
        {stress && <div aria-live="polite" data-testid="stress-result">
          <dl className="result-totals">
            <div><dt>Mapped gain / loss</dt><dd>{money(stress.mapped_pnl_inr)}</dd></div>
            <div><dt>Portfolio return</dt><dd>{percent(stress.portfolio_return)}</dd></div>
            <div><dt>Post-shock value</dt><dd>{money(stress.post_shock_value_inr)}</dd></div>
            <div><dt>Unmapped holdings</dt><dd>{money(stress.unknown_inr)}</dd></div>
          </dl>
          <div className="table-scroll"><table><thead><tr><th scope="col">Sector</th><th scope="col">Exposure</th><th scope="col">Gain / loss</th></tr></thead>
            <tbody>{Object.entries(stress.sector_exposure_inr).map(([sector, exposure]) =>
              <tr key={sector}><th scope="row">{options.sectors[sector]}</th><td>{money(exposure)}</td><td>{money(stress.sector_pnl_inr[sector])}</td></tr>)}</tbody>
          </table></div>
          <details><summary>Holding contributions</summary><table><tbody>{Object.entries(stress.holding_pnl_inr).map(([ticker, pnl]) =>
            <tr key={ticker}><th scope="row">{ticker}</th><td>{money(pnl)}</td></tr>)}</tbody></table></details>
          <details><summary>Scenario assumptions · mapping {stress.mapping_as_of}</summary><ul>{stress.assumptions.map(text => <li key={text}>{text}</li>)}</ul></details>
        </div>}
      </article>
    </div>
  </section>;
}

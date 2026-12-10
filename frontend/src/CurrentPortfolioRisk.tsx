import { useEffect, useState } from 'react';
import type { components } from './api';
import type { PortfolioSnapshot } from './PortfolioEntry';
import { useGovernance } from './GovernanceContext';

type Risk = components['schemas']['CurrentPortfolioRisk'];
const fmt = (v: number | null | undefined, percent = false) => v == null ? 'Unavailable' :
  new Intl.NumberFormat('en-IN', { style: percent ? 'percent' : 'decimal', maximumFractionDigits: 2 }).format(v);

export default function CurrentPortfolioRisk({ portfolio }: { portfolio: PortfolioSnapshot }) {
  const { headers } = useGovernance();
  const [risk, setRisk] = useState<Risk>();
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const compatible = portfolio.model_compatible && portfolio.snapshot_date_compatible;
  useEffect(() => {
    if (!compatible) return;
    const controller = new AbortController();
    fetch('/api/portfolio/current-risk', { method: 'POST', headers: { 'Content-Type': 'application/json', ...headers },
      body: JSON.stringify({ positions_inr: portfolio.positions_inr, as_of: portfolio.as_of }), signal: controller.signal,
    }).then(async response => {
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail?.message ?? 'Current portfolio risk could not load.');
      setRisk(body); setError('');
    }).catch(e => { if (!controller.signal.aborted) setError(String(e)); });
    return () => controller.abort();
  }, [portfolio, compatible, attempt, headers]);
  return <section data-testid="current-portfolio-risk"><h2>Applied portfolio risk</h2>
    {!compatible ? <p>Risk metrics are unavailable for this complete portfolio at its valuation date.
      Your holdings are retained in full. Review the coverage warnings in the portfolio entry panel.</p> :
      error ? <div role="alert"><p>{error}</p><button onClick={() => { setError(''); setAttempt(n => n + 1); }}>Retry applied risk</button></div> :
      !risk ? <p role="status">Calculating applied portfolio risk…</p> : <>
        <p>{risk.start} → {risk.as_of} · {risk.observations} sessions · hypothetical daily-rebalanced history using current weights.</p>
        <div className="cards">{[
          ['Trailing annualized return', risk.metrics.annualized_return],
          ['Trailing annualized volatility', risk.metrics.annualized_volatility],
          ['Maximum drawdown', risk.metrics.max_drawdown],
        ].map(([label, value]) => <article key={String(label)}><h3>{label}</h3><strong>{fmt(value as number, true)}</strong></article>)}</div>
        <table><tbody><tr><th scope="row">Sharpe, zero risk-free rate</th><td>{fmt(risk.metrics.sharpe)}</td></tr>
          <tr><th scope="row">Historical daily CVaR</th><td>{fmt(risk.metrics.historical_cvar, true)}</td></tr>
          <tr><th scope="row">NIFTY 50 beta</th><td>{fmt(risk.benchmark_metrics.beta)}</td></tr></tbody></table>
        <ul>{risk.assumptions.map(a => <li key={a}>{a}</li>)}</ul>
      </>}
  </section>;
}

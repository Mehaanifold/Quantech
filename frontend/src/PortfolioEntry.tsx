import { useEffect, useRef, useState } from 'react';
import type { components } from './api';

export type PortfolioSnapshot = components['schemas']['PortfolioSnapshot'];
type Options = components['schemas']['PortfolioEntryOptions'];
type Mode = 'value' | 'quantity' | 'weight';
type Row = { id: number; ticker: string; value_inr: string; quantity: string; price_inr: string; weight_percent: string };
const fields: Record<Mode, (keyof Omit<Row, 'id' | 'ticker'>)[]> = {
  value: ['value_inr'], quantity: ['quantity', 'price_inr'], weight: ['weight_percent'],
};
const labels = { value_inr: 'Position value (INR)', quantity: 'Quantity', price_inr: 'Unit price (INR)', weight_percent: 'Weight (%)' };
const money = (value: number) => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(value);
const percent = (value: number) => new Intl.NumberFormat('en-IN', { style: 'percent', maximumFractionDigits: 4 }).format(value);
const row = (id: number, ticker = ''): Row => ({ id, ticker, value_inr: '', quantity: '', price_inr: '', weight_percent: '' });

export default function PortfolioEntry({ active, onApply }: {
  active?: PortfolioSnapshot; onApply: (portfolio: PortfolioSnapshot | undefined) => void;
}) {
  const [options, setOptions] = useState<Options>();
  const [optionsError, setOptionsError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [source, setSource] = useState('manual');
  const [mode, setMode] = useState<Mode>('value');
  const [asOf, setAsOf] = useState('');
  const [capital, setCapital] = useState('1000000');
  const [rows, setRows] = useState<Row[]>([{ ...row(0, 'TCS.NS'), value_inr: '60000' }, { ...row(1, 'HDFCBANK.NS'), value_inr: '40000' }]);
  const [csv, setCsv] = useState('');
  const [filename, setFilename] = useState('');
  const [error, setError] = useState('');
  const [issues, setIssues] = useState<{ row?: number | null; field: string; message: string }[]>([]);
  const [review, setReview] = useState<{ key: string; portfolio: PortfolioSnapshot }>();
  const [pending, setPending] = useState<string>();
  const nextId = useRef(2);
  const fileRead = useRef(0);
  const request = useRef<AbortController>();
  const key = JSON.stringify([source, mode, asOf, capital, rows, csv]);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/portfolio/entry-options', { signal: controller.signal }).then(async response => {
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail?.message ?? 'Portfolio entry settings could not load.');
      setOptions(body); setAsOf(current => current || body.default_as_of); setOptionsError('');
    }).catch(e => { if (!controller.signal.aborted) setOptionsError(String(e)); });
    return () => controller.abort();
  }, [attempt]);
  useEffect(() => () => request.current?.abort(), [key]);
  const preview = review?.key === key ? review.portfolio : undefined;

  function editRow(id: number, field: keyof Row, value: string) {
    setRows(current => current.map(item => item.id === id ? { ...item, [field]: value } : item));
    setError(''); setIssues([]);
  }
  async function readFile(file?: File) {
    const generation = ++fileRead.current;
    request.current?.abort(); setReview(undefined); setError(''); setIssues([]); setCsv(''); setFilename('');
    if (!file) return;
    if (file.size > (options?.max_csv_bytes ?? 65536)) { setError('Choose a UTF-8 CSV file no larger than 64 KiB.'); return; }
    try {
      // Fatal decoding rejects invalid UTF-8 instead of silently replacing bytes.
      const text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
      if (fileRead.current === generation) { setCsv(text); setFilename(file.name); }
    } catch { if (fileRead.current === generation) setError('The file must be valid UTF-8 text.'); }
  }
  async function validate() {
    request.current?.abort();
    const controller = new AbortController(); request.current = controller;
    setPending(key); setError(''); setIssues([]); setReview(undefined);
    try {
      const body = source === 'csv' ? {
        csv_text: csv, as_of: asOf, ...(mode === 'weight' ? { portfolio_value_inr: capital } : {}),
      } : {
        mode, as_of: asOf, ...(mode === 'weight' ? { portfolio_value_inr: capital } : {}),
        holdings: rows.map(item => ({ ticker: item.ticker,
          ...Object.fromEntries(fields[mode].map(field => [field, item[field]])) })),
      };
      const response = await fetch('/api/portfolio/' + (source === 'csv' ? 'import/csv' : 'preview'), {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: controller.signal,
      });
      const result = await response.json();
      if (controller.signal.aborted) return;
      if (!response.ok) {
        if (Array.isArray(result.detail)) {
          setIssues(result.detail.map((entry: { loc: (string | number)[]; msg: string }) => ({
            row: typeof entry.loc[2] === 'number' ? entry.loc[2] + 1 : null,
            field: String(entry.loc.at(-1) ?? 'portfolio'), message: entry.msg,
          })));
        } else setIssues(result.detail?.issues ?? []);
        throw new Error(result.detail?.message ?? 'Review the input errors before applying.');
      }
      setReview({ key, portfolio: result });
    } catch (e) { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : String(e)); }
    finally { if (!controller.signal.aborted) setPending(undefined); }
  }

  if (optionsError) return <section role="alert"><h2>Portfolio entry unavailable</h2><p>{optionsError}</p>
    <button onClick={() => { setOptionsError(''); setAttempt(n => n + 1); }}>Retry portfolio entry</button></section>;
  if (!options) return <section><h2>Your portfolio</h2><p role="status">Loading supported instruments…</p></section>;
  return <section className="portfolio-entry" aria-labelledby="portfolio-entry-title">
    <h2 id="portfolio-entry-title">Your portfolio</h2>
    <p>Enter INR position values, quantities with your dated unit prices, or weights with a capital amount.
      Review the values, then apply one portfolio to the analysis tools.</p>
    {active && <div className="context" data-testid="active-portfolio">
      <strong>Applied portfolio · {money(active.value_inr!)} · {active.as_of}</strong>
      <p>{active.holdings.length} holdings. Draft edits do not replace this portfolio until you review and apply them.</p>
      <details><summary>Applied holdings and weights</summary><div className="table-scroll"><table>
        <thead><tr><th scope="col">Instrument</th><th scope="col">Quantity</th><th scope="col">INR value</th><th scope="col">Weight</th></tr></thead>
        <tbody>{active.holdings.map(h => <tr key={h.ticker}><th scope="row">{h.ticker}</th><td>{h.quantity ?? '—'}</td>
          <td>{money(h.value_inr)}</td><td>{percent(h.weight)}</td></tr>)}</tbody>
      </table></div></details>
      <button onClick={() => {
        setSource('manual'); setMode(active.mode); setAsOf(active.as_of); setCapital(String(active.value_inr));
        setRows(active.holdings.map(h => ({ id: nextId.current++, ticker: h.ticker, value_inr: String(h.value_inr),
          quantity: h.quantity == null ? '' : String(h.quantity), price_inr: h.price_inr == null ? '' : String(h.price_inr),
          weight_percent: String(h.weight * 100) })));
        setError(''); setIssues([]); setReview(undefined);
      }}>Edit applied holdings</button>{' '}
      <button onClick={() => onApply(undefined)}>Clear applied portfolio</button>
      <ul>{active.warnings.map(text => <li key={text}>{text}</li>)}</ul>
    </div>}
    <form onSubmit={e => { e.preventDefault(); void validate(); }}>
      <div className="control-grid">
        <label>Entry source<select aria-label="Entry source" value={source} onChange={e => { setSource(e.target.value); setError(''); setIssues([]); }}>
          <option value="manual">Manual holdings</option><option value="csv">CSV file</option>
        </select></label>
        <label>Entry format<select aria-label="Entry format" value={mode} onChange={e => { setMode(e.target.value as Mode); setError(''); setIssues([]); }}>
          <option value="value">INR position values</option><option value="quantity">Quantities and INR unit prices</option><option value="weight">Weights and INR capital</option>
        </select></label>
        <label>Portfolio valuation date<input type="date" required value={asOf} onChange={e => { setAsOf(e.target.value); setError(''); setIssues([]); }}/></label>
        {mode === 'weight' && <label>Weight portfolio value (INR)<input type="number" required min="0.00000001" max="1000000000000000" step="any"
          value={capital} onChange={e => setCapital(e.target.value)}/></label>}
      </div>
      {source === 'manual' ? <fieldset><legend>Manual holding rows</legend>
        {rows.map((item, index) => <div className="holding-row" key={item.id}>
          <label>Holding {index + 1} instrument<select aria-label={'Holding ' + (index + 1) + ' instrument'} required value={item.ticker}
            onChange={e => editRow(item.id, 'ticker', e.target.value)}>
            <option value="">Select instrument</option>{options.instruments.map(ticker => <option key={ticker}>{ticker}</option>)}
          </select></label>
          {fields[mode].map(field => <label key={field}>{labels[field]} · row {index + 1}<input type="number" required min="0.00000001" step="any"
            max={field === 'weight_percent' ? '100' : '1000000000000000'} value={item[field]}
            onChange={e => editRow(item.id, field, e.target.value)}/></label>)}
          <button type="button" disabled={rows.length === 1} onClick={() => setRows(current => current.filter(r => r.id !== item.id))}
            aria-label={'Remove holding ' + (index + 1)}>Remove</button>
        </div>)}
        <button type="button" disabled={rows.length >= options.max_holdings} onClick={() => setRows(current => [...current, row(nextId.current++)])}>Add holding</button>
      </fieldset> : <div>
        <label>Portfolio CSV file<input type="file" accept=".csv,text/csv" onChange={e => void readFile(e.target.files?.[0])}/></label>
        <p className="note">UTF-8, comma-delimited, up to 64 KiB. Match the selected entry format to the template.
          Weight files also require the capital amount above. Blank lines are ignored; duplicate tickers are rejected.</p>
        <a download={'quantech-' + mode + '.csv'} href={'data:text/csv;charset=utf-8,' + encodeURIComponent(options.csv_templates[mode])}>Download {mode} CSV template</a>
        {filename && <p>{filename} selected. File contents are validated by the portfolio API and are not stored.</p>}
      </div>}
      {mode === 'quantity' && <p className="note">Use your own unadjusted INR unit price at the valuation date. Prices are not fetched or verified.
        Fractional quantities are permitted for research; execution lot sizes are not enforced.</p>}
      <button type="submit" disabled={pending === key || (source === 'csv' && !csv)}>{pending === key ? 'Reviewing…' : 'Review portfolio'}</button>
    </form>
    {error && <div role="alert"><p>{error}</p>{issues.length > 0 && <ul>{issues.map((issue, i) => <li key={i}>
      {issue.row != null ? 'Row ' + issue.row + ' · ' : ''}{issue.field}: {issue.message}
    </li>)}</ul>}</div>}
    {preview && <div data-testid="portfolio-preview" aria-live="polite"><h3>Review portfolio · {money(preview.value_inr!)}</h3>
      <p>Valuation date {preview.as_of} · User-supplied INR values</p>
      <div className="table-scroll"><table><thead><tr><th scope="col">Instrument</th><th scope="col">Quantity</th><th scope="col">Unit price</th><th scope="col">Position value</th><th scope="col">Weight</th></tr></thead>
        <tbody>{preview.holdings.map(h => <tr key={h.ticker}><th scope="row">{h.ticker}</th><td>{h.quantity ?? '—'}</td>
          <td>{h.price_inr == null ? '—' : money(h.price_inr)}</td><td>{money(h.value_inr)}</td><td>{percent(h.weight)}</td></tr>)}</tbody></table></div>
      <ul>{preview.warnings.map(text => <li key={text}>{text}</li>)}</ul>
      <button onClick={() => onApply(preview)}>Apply reviewed portfolio</button>
    </div>}
    <details><summary>Portfolio entry assumptions</summary><ul>{options.assumptions.map(text => <li key={text}>{text}</li>)}</ul></details>
  </section>;
}

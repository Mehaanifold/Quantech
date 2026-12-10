import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import type { components } from './api';
import './style.css';

type Health = components['schemas']['Health'];
type Audit = components['schemas']['AuditStatus'];

function App() {
  const [health, setHealth] = useState<Health>();
  const [audit, setAudit] = useState<Audit>();
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const responses = await Promise.all(['/health', '/data/audit'].map(path =>
          fetch('/api' + path, { signal: controller.signal })));
        if (responses.some(r => !r.ok)) throw new Error('The API could not load the project status.');
        const [h, a] = await Promise.all(responses.map(r => r.json()));
        setHealth(h); setAudit(a);
      } catch (e) {
        if (!controller.signal.aborted) setError(String(e));
      }
    }
    void load();
    return () => controller.abort();
  }, []);
  return <main>
    <header>QUANTECH <span>Portfolio research · INR</span></header>
    <h1>Build confidence in<br/>your portfolio analysis.</h1>
    <p>The data audit establishes the foundation for volatility forecasts, liquidity analysis and sector stress tests.</p>
    {error ? <p role="alert">{error} Start the backend and refresh this page.</p> :
      <section aria-live="polite">
        <h2>Project status</h2>
        <p>API {health ? health.status + ' · version ' + health.version : 'connecting…'}</p>
        <p>Data audit {audit ? (audit.available ? 'available' : 'awaiting first refresh') : 'loading…'}</p>
        {audit?.report && <details><summary>Inspect audit evidence</summary><pre>{audit.report}</pre></details>}
      </section>}
  </main>;
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);

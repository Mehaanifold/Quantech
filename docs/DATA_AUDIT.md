# Data availability audit

Fetched UTC 2026-12-10T09:25:48.366863+00:00. Requested 2010-01-01 through 2026-12-10 exclusive.

Successful series 19/19. Common history across available series 15.41 years, 3760 sessions. Universe ready True.

| Instrument | Status | First | Last | Rows | Missing ratio |
|---|---|---|---|---|---|
| ^NSEI | ok | 2010-01-04 | 2026-12-09 | 4159 | 0.0 |
| ^NSEBANK | ok | 2010-01-04 | 2026-12-09 | 4174 | 0.00024044241404183698 |
| ^CNXIT | ok | 2010-01-04 | 2026-12-09 | 4174 | 0.00024044241404183698 |
| ^CNXPHARMA | ok | 2011-01-31 | 2026-12-09 | 3904 | 0.06515989420533783 |
| ^CNXAUTO | ok | 2011-07-12 | 2026-12-09 | 3778 | 0.09521519596056745 |
| ^CNXENERGY | ok | 2011-01-31 | 2026-12-09 | 3890 | 0.06852608800192354 |
| ^INDIAVIX | ok | 2010-01-04 | 2026-12-09 | 4158 | 0.004087521038711229 |
| GOLDBEES.NS | ok | 2010-01-04 | 2026-12-08 | 4177 | 0.00048088482808367395 |
| LIQUIDBEES.NS | ok | 2010-01-04 | 2026-12-08 | 4178 | 0.00048088482808367395 |
| RELIANCE.NS | ok | 2010-01-04 | 2026-12-09 | 4180 | 0.0 |
| TCS.NS | ok | 2010-01-04 | 2026-12-09 | 4180 | 0.0 |
| INFY.NS | ok | 2010-01-04 | 2026-12-09 | 4180 | 0.0 |
| HDFCBANK.NS | ok | 2010-01-04 | 2026-12-09 | 4180 | 0.0 |
| ICICIBANK.NS | ok | 2010-01-04 | 2026-12-09 | 4180 | 0.0 |
| SBIN.NS | ok | 2010-01-04 | 2026-12-09 | 4180 | 0.0 |
| ITC.NS | ok | 2010-01-04 | 2026-12-09 | 4180 | 0.0 |
| LT.NS | ok | 2010-01-04 | 2026-12-09 | 4180 | 0.0 |
| SUNPHARMA.NS | ok | 2010-01-04 | 2026-12-09 | 4180 | 0.0 |
| MARUTI.NS | ok | 2010-01-04 | 2026-12-09 | 4180 | 0.0 |

## Interpretation

Missing sessions are measured against observed NIFTY 50 dates over the entire requested benchmark history, including dates before an instrument's inception. Exchange holiday verification remains a later data-engine check. Common history covers successful series only. Final universe selection requires all required series.

Index levels exclude dividends. Provider adjusted prices require corporate-action review before model training. Index volumes cannot estimate executable liquidity. ETF/share volume is provisional until split compatibility and turnover units are checked. Six consecutive flat returns trigger a stale-price flag. Outliers are review flags.

Cached snapshots and provenance-backed CSV imports provide offline operation. Independent live fallback integration remains pending. Never redistribute provider data without checking its usage terms.

Sources used by the audit adapter
- https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html
- https://www.niftyindices.com/reports/historical-data
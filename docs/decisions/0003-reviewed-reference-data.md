# Official reference checks and complete-window reporting

## Context

The provider's index calendar omits sessions present in other histories and official daily files. Downloaded historical prices and quantities can be adjusted by later corporate actions. An observed benchmark calendar alone cannot establish complete one-session return coverage.

## Decision

Use the committed 2026 NSE circular and amendments for current-year sessions. Use older successful NSE daily files to confirm individual historical sessions and a separately labeled XBOM calendar as a discrepancy detector. Preserve unresolved historical differences as findings. Build descriptive metrics on complete contiguous return windows and expose every window. The dashboard defaults to the latest window and identifies short samples.

Correct two Gold BeES prices using the official 19 and 20 December 2019 closes. Keep the raw snapshot unchanged and record the correction in the hashed policy. Retain Liquid BeES's exclusion from return analysis.

Use official INR turnover over the verified recent twenty-session window. Require the requested as-of date and full window coverage, and verify source hashes when loading reference values. Expose source gaps explicitly.

## Consequences

All metrics and validation artifacts include input hashes. APIs reject missing or stale artifacts. The saved dashboard remains available without raw cache files. Rebuilding calculations requires the identified local snapshots and reference files. Historical calendar adjudication and the debt/liquid total-return source remain open, so training-universe approval remains false.

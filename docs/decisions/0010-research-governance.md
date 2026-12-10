# Versioned research review and selective enforcement

## Context

The dashboard exposes multiple models and estimators whose data coverage, source dates and approval states differ. Current exposure violations must remain explainable. Policy checks must also apply to proposed allocations rather than merely decorating an input portfolio.

## Decision

Publish research policy profiles with asset, sector and HHI limits. Provide advisory and enforce settings per HTTP request and an explicit production-model requirement. Expose live evidence integrity/freshness, reviewed quality gaps and measured model comparisons through a stateless governance service. Preserve diagnostic access to existing exposure breaches while tightening optimizer caps and independently checking returned candidates.

Use source-specific blockers, server dates, policy/assessment fingerprints and response headers. Keep original successful analytical response contracts compatible. Reset browser results when controls change. Preserve warnings and failed findings rather than asserting overall production approval.

## Consequences

This remains research decision support, not regulatory certification, authentication or a broker execution control. Advisory requests remain available. HHI post-check rejection does not prove infeasibility. Turnover coverage ending before the classifier date is explicitly surfaced. Optional dynamic/news features stay disabled and no external API key is required. Production/model/data/release gates remain open for Phase 10 and further research.

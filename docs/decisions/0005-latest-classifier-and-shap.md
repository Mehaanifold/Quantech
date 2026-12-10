# Latest-session classifier and explanation serving

## Context

Recent feature windows were interrupted by provider gaps on verified special sessions, a missing VIX close and an absent latest gold close. The classifier prototype needed complete source evidence before serving a current tier.

## Decision

Add a source-reconciled repair ledger with 28 actual values. Preserve raw caches. Use previous provider adjustment factors for adjusted equity closes, with adjacent-factor continuity checks. Rebuild the experimental model under its fixed evaluation protocol and publish its data version.

Serve a native LightGBM artifact and a reviewed recent panel. Recompute the shared causal features for each request. Explain predicted and High class raw scores with additive Tree SHAP. Expose the current date, training period, cutoff values, calibration status and model limitations in both API and dashboard.

## Consequences

The latest supported session is 9 December 2026. The revised evaluation is research evidence after earlier held-out inspection. The classifier remains experimental. Persistence's held-out advantage and unresolved broader data conventions remain visible.

# Separate simulation, replay and market-state evidence

## Context

The current portfolio tools need future-distribution experiments, actual historical event repricing and market-state diagnostics. These answer different questions. Missing prices must not become artificial returns, and state probabilities estimated from later data would leak into earlier diagnostics.

## Decision

Use seeded shrunk log-Gaussian draws and joint non-circular moving blocks with explicit log-drift assumptions. Buy and hold through simulated paths, report terminal signed tails and distinguish sampling uncertainty from model uncertainty. Replay fixed named windows only with complete exact cached prices and reconcile per-holding attribution.

Use a three-state diagonal Gaussian HMM with segmented Baum-Welch training. Anchor expanding-calendar refit boundaries, use a finite trailing training span ending before each prediction block, and display forward-filtered probabilities. Expose convergence/gap diagnostics and a labeled deterministic fallback. Use committed offline regime evidence with provenance checks rather than refitting models during dashboard requests.

## Consequences

Simulations are conditional model experiments, event replays use current survivor weights retrospectively, and HMM states remain uncalibrated relative diagnostics. The 2008 event is unavailable. Missing held-asset coverage disables the full simulation/replay rather than dropping sleeves. Regimes are independent of holdings and do not change allocations or saved backtests. Optional combined price/volume execution and earlier production/research gates remain open.

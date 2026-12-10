# Independent-window chronological strategy evaluation

## Context

Existing deployment models train through late 2026 and would leak future labels into historical rebalancing. Missing reviewed prices interrupt the continuous feature histories. Signal-time turnover can differ from executable turnover after market drift.

## Decision

Use independently reset, common-date windows after 252 continuous warm-up sessions. Refit the fixed experimental LightGBM and train-only thresholds at each counterfactual signal using strictly matured labels before a 20-session embargo. Keep the deployment model outside historical decisions. Use next-close fills after old holdings earn that day's return and charge proportional fees on drifted actual turnover. Reject entire orders above the execution cap.

Use a fixed prediction-count budget for offline counterfactual searches and retain failed outcomes. Publish separate paths, audit logs, coverage and paired block-bootstrap intervals through a provenance-checked offline report.

## Consequences

Only 227 test sessions across three independent windows survive the current policy. Static current-universe/sector assignments and retrospective corrections prevent a point-in-time-universe claim. These historical windows are not an untouched final holdout. Short-window annualized returns and conditional bootstrap intervals cannot establish production strategy superiority. Liquidity-aware execution and further validation remain future work.

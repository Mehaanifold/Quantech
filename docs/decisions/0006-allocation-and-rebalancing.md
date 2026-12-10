# Constrained allocation and bounded counterfactuals

## Context

The user needs practical allocation comparisons and rebalancing candidates over the same portfolio and model snapshot. Historical covariance estimates and classifier probabilities represent different quantities.

## Decision

Use Ledoit-Wolf covariance, classical HRP and convex constrained minimum variance. Label projected HRP and constrained equal-weight variants. Treat profile volatility values as ceilings, and expose infeasible outcomes.

Use a bounded sparse-transfer beam search with explicit target confidence, locks, turnover, model rescoring and backward pruning. Derive depth from the requested budget and account for fractional holdings. Preserve the existing shared causal features through a tested vectorized batch implementation.

## Consequences

The default Low ceiling is infeasible for the present equity/gold universe. Custom overrides remain explicit. Counterfactuals have a four-second search budget and a heuristic optimality claim limited to examined states. Gross trades and separate estimated fees follow the one-way turnover convention.

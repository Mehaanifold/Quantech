# Allocation and counterfactual rebalancing

## Snapshot and shared inputs

These tools use the classifier weight editor and the reviewed 9 December 2026 snapshot. Both operate offline. The estimation window contains the latest 252 completed daily returns across the eleven supported equity/gold holdings.

GET /allocation/options provides assets, profile limits and illustrative portfolio examples. POST /portfolio/recommend compares allocations. POST /portfolio/counterfactual searches for a classifier target. Each endpoint has typed Pydantic/OpenAPI contracts and generated TypeScript types.

## Covariance and allocation

Ledoit-Wolf estimates daily covariance before every optimizer context. HRP derives correlations from that covariance, applies single-linkage clustering, orders leaves, and recursively bisects the ordered universe using inverse-variance cluster risk. When caps, locks, turnover or volatility limits require changes, a convex nearest-weight projection is explicitly labeled projected_hrp.

Minimum variance minimizes the covariance quadratic form through CVXPY/Clarabel. Equal weight supplies a reference allocation. A constrained projection of that reference is labeled constrained_equal_weight. Every returned vector is checked independently for budget, long-only weights, asset and sector caps, locked weights, one-way turnover and annualized covariance-volatility ceiling. Failed solves return a status and null weights.

Expected returns are absent from the optimization objective. The return/CVaR figures describe the trailing daily-rebalanced hypothetical path.

## Research profile defaults

| Profile | Maximum asset | Maximum sector group | Annualized covariance-volatility ceiling |
|---|---|---|---|
| Low | 25% | 40% | 10% |
| Medium | 35% | 50% | 18% |
| High | 40% | 60% | 30% |

These are explicit research policy ceilings. Classifier terciles define a separate relative future-volatility target. The implementation avoids forcing a volatility floor, which could require increasing risk and create a nonconvex constraint.

The current universe cannot satisfy the default Low volatility ceiling. Its minimum attainable estimated volatility exceeds ten percent. The system reports that infeasibility. Users can explicitly override ceilings and caps. Sector groups reuse the dated scenario assignments, including the simplified whole-share oil/gas assignment for diversified Reliance.

## Turnover and costs

One-way turnover equals half the sum of absolute net weight changes. Estimated INR cost equals input portfolio value × one-way turnover × cost_bps / 10,000. At INR 1,000,000, three-percent turnover and fifteen bps per unit of turnover cost INR 45. Trade amounts reference capital before fees and sum to zero. Fee funding is separate from these gross trades.

## Counterfactual search

The default target is one predicted tier lower. Its profile supplies the default constraints, with explicit request overrides replacing individual limits. A qualifying candidate must have an argmax tier at or below the target and cumulative target-or-lower probability of at least 0.55.

The bounded derivative-free beam search transfers up to one percentage point from a donor to a receiver. Defaults use a five-state beam and five ranked donors/receivers. Donors favor weight size and marginal variance, while receivers favor low marginal variance. States are scored by cumulative target probability minus 0.5 × one-way turnover, with lower covariance variance breaking score ties.

Net turnover grows during forward exploration. Search depth derives from the turnover budget and transfer step, with an allowance for fractional initial holdings. A thirty-percent budget therefore supports moves beyond the earlier twenty-transfer limit. Candidates preserve locked assets and cannot worsen existing asset/sector-cap violations. Only states satisfying every final constraint can qualify.

The feature engine computes all candidate features in a vectorized batch using the same definitions as single-portfolio inference. Tests compare those values against the full rolling-history implementation. India VIX inputs stay fixed. The native model scores each batch at once. Backward pruning attempts to undo net transfers while retaining the full target and constraints.

The current four-second search budget bounds exploration and pruning. Traversal is deterministic when that budget permits completion. Wall-clock termination can vary with hardware, and timed_out records it. The curve reports best probabilities examined at each turnover, including intermediate states that may violate final risk constraints.

A convex feasibility check precedes the search. If no verified feasible allocation exists, the response retains the original state and gives a reason. If the beam finds no qualifying state, the response gives the best state examined. Search failure alone does not prove absence of a solution.

Every selected result is independently rescored through the public classifier entry point, including SHAP. The response includes original/resulting weights, net trades, before/after tiers and probabilities, costs, historical metrics, High-class SHAP differences, applied constraints and the examined trade-off curve.

The result is the lowest-turnover qualifying change found in this search. The heuristic supplies no global optimum or causal risk guarantee. A warning identifies cases where the predicted tier falls while trailing realized volatility does not.

## Evidence and reproduction

Run python scripts/build_rebalancing_fixtures.py from the project environment to rebuild the examples. Three default-profile fixtures cover diversified, tech-heavy and gold-heavy portfolios, including unsuccessful outcomes. A separately labeled fixture explicitly overrides the Low volatility ceiling to eighteen percent and finds a three-percent change. This demonstrates a model-tier target under the stated custom ceiling.

Unit and property tests cover hand-computed HRP/minimum variance, covariance quality, caps/locks/turnover, infeasible constraints, fixed market state, independent rescoring, costs and deterministic completed searches. A responsive synthetic predictor verifies a twenty-five-transfer solution. A tiny-grid exhaustive search checks a case where the heuristic reaches the true minimum.

Browser tests exercise allocation comparison, infeasible caps, successful and unsuccessful searches, locked zero-turnover portfolios, stale-result clearing and narrow screens. Cold runtime/model parsing is serialized and cached to handle concurrent dashboard requests.

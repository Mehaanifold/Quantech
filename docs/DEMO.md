# Reviewer walkthrough

Start the development servers with `python scripts/dev.py`, or use the production Compose quickstart. Open the dashboard and follow this six-minute walkthrough. The API documentation is at `/api/docs` through the production proxy, or port 8000 `/docs` during development.

1. Review the frozen price date, eligible assets and data-validation flags. Explain why missing data remain missing and Liquid BeES is excluded from the classifier.
2. Enter or import a portfolio, review quantities/marks or INR values, then apply it. Demonstrate that editing a draft does not silently change applied results. User marks are unverified.
3. Inspect portfolio risk and the experimental volatility tier. Read the annualized class cutoffs, training cutoff, uncalibrated probabilities and local SHAP contributions. Probabilities concern volatility classes, not loss probabilities.
4. Examine HRP/minimum-variance proposals and counterfactuals. Keep the displayed feasibility constraints. A failed target is evidence of infeasibility, not permission to silently relax limits.
5. Use HDFC Bank INR 300,000, TCS INR 300,000, Reliance INR 200,000 and GoldBeES INR 200,000 for liquidity and sector stress. At 10% participation, capacity covers this illustrative portfolio in one modeled session. Banking -30%, IT -25%, oil/gas -35% produce INR 235,000 direct loss. Explain constant-capacity and whole-share sector assumptions.
6. Compare Gaussian and block-bootstrap simulations with the same seed. Replay COVID for the current mix and show that the 2008 event is unavailable. Filtered market regimes describe market state; they are not certain forecasts.
7. Open independent backtest windows and compare net results, costs, constraints and uncertainty. The saved equal-weight strategy study is separate from the manually entered portfolio. Show all three windows rather than presenting a joined equity curve.
8. Switch governance from advisory to enforce and require an approved model. The experimental classifier must be blocked. Show source-age/turnover coverage warnings and the policy fingerprint.

Finish with `python scripts/verify_release.py`. Show its integrity count, deterministic comparisons and measured call timings. Presentation source and the editable deck are under `docs/presentation`.

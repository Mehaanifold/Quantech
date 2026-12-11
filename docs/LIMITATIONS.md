# Current limitations

The present-day instrument universe creates survivorship bias. Historical membership, source revisions and calendar discrepancies still need reconciliation. The price/index return conventions can differ in dividend treatment. Liquid BeES is excluded from the classifier pending distribution-aware total returns. Missing eligible sessions remain missing; reports do not bridge quality gaps.

The legacy classifier is experimental and uncalibrated. A separate calibrated logistic research candidate is available, but reliable improvement on the reused later audit was not established. Logistic regression leads purged mean macro F1 and persistence leads the later holdout. LightGBM integration is not model selection or production approval. Synthetic portfolios share market episodes, so 118,500 portfolio/date rows do not represent 118,500 independent observations. Probability calibration, nested selection and an untouched final evaluation remain research gates. SHAP attributes raw model margins and is not a causal explanation or a loss forecast.

The strategy backtest contains only three independent windows and 227 daily returns. The current universe and repaired data are retrospective. Annualized values for short windows and block-bootstrap intervals have limited inferential value. Costs are simplified and saved strategies do not inherit the dashboard's manual portfolio. HRP, minimum variance and counterfactuals depend on trailing estimates and constraints, with no guarantee of future improvement.

Liquidity uses constant participation in median traded value, omitting spread, nonlinear impact, circuits and settlement. Index levels are not executable liquidity. Capacity is not a guaranteed fill. Turnover ends on 8 December 2026, one session before the latest price snapshot. Direct sector shocks use simplified whole-share mappings and omit oil pass-through and cross-sector spillovers.

Simulations are conditional distributions under chosen drift, estimation windows and generators. Their Monte Carlo intervals measure sampling uncertainty, not full model uncertainty. Historical replays apply a current mix hypothetically at event start; unavailable endpoints are not fabricated. Regime labels can change under future refits and are not certain forecasts.

Manual prices and quantities are user inputs, not verified valuations. The service does not persist accounts, connect to a broker or execute trades. Governance is a research policy layer, not regulatory certification, suitability assessment or production model approval. Source freshness uses the actual server date and warnings will grow as the frozen snapshot ages.

Offline serving and historical report rebuilds use committed frozen evidence. Original ingestion and initial classifier-training refresh still require reviewed source material. Dependency installation requires network access and native numerical libraries can differ slightly across platforms. The release manifest detects accidental drift relative to a reviewed commit; it is not a signed attestation or proof of source authenticity. See [REPRODUCIBILITY.md](REPRODUCIBILITY.md).

Deployment setup supports a local/private containerized demo. Public hosting, TLS, authentication, gateway rate limits, production monitoring and operational model approval are separate deployment work. See [DEPLOYMENT.md](DEPLOYMENT.md).

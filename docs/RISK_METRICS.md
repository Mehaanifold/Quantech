# Risk metrics

The library consumes finite simple daily returns in session order. It rejects missing observations, duplicate indices, unsorted indices and returns below minus 100%. Callers choose and disclose complete observation windows. No implicit filling or benchmark alignment occurs.

```python
from quantech.risk.metrics import MetricConfig, risk_metrics, benchmark_metrics
from quantech.risk.portfolio import portfolio_returns

config = MetricConfig(annualization=252, risk_free_annual=0.0, confidence=0.95)
portfolio = portfolio_returns(asset_returns, weights, daily_rebalanced=False)
summary = risk_metrics(portfolio, config)
comparison = benchmark_metrics(portfolio, benchmark_returns, config)
```

| Output | Convention |
|---|---|
| Annualized return | Compounded growth raised to annualization / observation count |
| Annualized volatility | Sample standard deviation multiplied by square root of annualization |
| Sharpe | Mean daily excess return / sample deviation, annualized |
| Sortino | Mean daily excess return / downside RMS over all sessions, annualized |
| Drawdown | Wealth relative to running peak including starting capital |
| Maximum drawdown | Positive magnitude of deepest loss |
| Calmar | Annualized compounded return / maximum drawdown |
| Historical VaR | Negative lower-tail return quantile with linear interpolation |
| Historical CVaR | Negative mean of exactly the worst tail mass, with fractional boundary weight |
| Normal VaR/CVaR | Gaussian mean and sample deviation; can understate heavy tails |
| Beta | Sample covariance with benchmark / sample benchmark variance |
| Jensen alpha | Daily excess-return OLS intercept multiplied by annualization |
| Tracking error | Sample deviation of active returns, annualized |
| Information ratio | Annualized mean active return / tracking error |
| Up/down capture | Portfolio mean / benchmark mean on positive/negative benchmark sessions |
| Kupiec | Unconditional-coverage likelihood ratio with asymptotic chi-square(1) p-value |

VaR/CVaR use signed losses, so a profitable tail can produce negative loss. These are one-session estimates. Historical VaR and CVaR use distinct finite-sample quantile conventions, stated above. Undefined ratios and single-observation sample deviations return None for JSON null. Capture is a decimal ratio, with 1 meaning equal capture. Risk-free input is an annual effective return converted to a daily effective return.

The default zero risk-free assumption is configured explicitly in config/risk.yaml. It supplies a research hurdle while a dated INR T-bill source is pending. Change this assumption when comparing to published Sharpe figures.

Kupiec consumes date-aligned previously issued loss-VaR forecasts. An in-sample tail quantile repeated over its own training returns is insufficient evidence of predictive calibration. The caller owns forecast timing.

Portfolio aggregation defaults to buy-and-hold weights that drift as assets move. Daily rebalancing is an explicit alternative used later for the model's fixed-weight label definition. Fees and rebalance execution belong to the later backtest engine.

## Reproduce the descriptive report

```powershell
.\.venv\Scripts\python scripts/review_data.py
.\.venv\Scripts\python scripts/build_risk_report.py
```

The report uses eleven eligible holdings, excluding Liquid BeES, with initial equal weights. Before computing returns, it reindexes prices to the union of observed instrument dates and confirmed official reference dates. In 2026 it applies the circular-based NSE calendar with election and special-session amendments. Each complete contiguous window of at least two returns gets an independent buy-and-hold report. The longest complete window supplies the top-level example. Its omitted-session count is explicit. Windows restart at equal weight and must be interpreted individually.

Official split-window verification has replaced the initial gold quarantine with two explicit corrected prices. Calendar gaps continue to split the samples, including missing special sessions. All complete windows appear in contiguous_window_reports. The report is descriptive evidence for the calculation layer. It carries hashes for all configuration and reference inputs.

## API and dashboard

GET /risk/report serves the typed research report. GET /data/validation serves check outcomes and per-instrument evidence. Both operate from generated artifacts without network access or a local raw-data cache. Missing reports return 503. Changed input hashes return 409 until the reports are rebuilt.

The dashboard defaults to the latest complete window and supports selecting any other complete window. It shows initial holdings, drift assumptions, annualization, the configured risk-free rate, tail confidence and source limitations. A short-window message identifies samples below sixty observations. This display choice avoids implying that the latest short period provides a stable long-run estimate.

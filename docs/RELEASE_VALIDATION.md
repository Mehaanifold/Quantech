# Phase 10 release validation

Local review date: 11 December 2026. Environment: Windows 11, Python 3.12.16 and locked application dependencies. Machine-specific API timings and versions are in [local_verification.json](../artifacts/release/local_verification.json).

| Check | Observed result |
| --- | --- |
| Backend suite | 176 passed |
| Dashboard browser suite | 24 passed |
| Python lint and API strict typing | Passed |
| Frontend lint, type generation and production build | Passed |
| Frozen serving bundle | 140 normalized-text fingerprints verified |
| Offline examples | Liquidity, sector stress, simulation, replay, allocation, counterfactual and classifier reproduced |
| Separate checkout without raw cache | Offline serving verification passed |
| Historical research rebuild | Backtest, regime, summary, simulation and replay outputs reproduced |
| Rebuild comparison | All five normalized-text hashes identical locally |
| Editable presentation | 12 slides rendered and reviewed; package/layout/font/notes/re-import checks passed |

The historical rebuild reconstructed the backtest dataset without a pre-existing backtest Parquet cache. Evidence hashes are saved in [reproduction.json](../artifacts/release/reproduction.json). This does not claim regeneration of the original ingestion archive or original classifier training bundle.

The serving verifier records 24 calls across 18 distinct endpoint paths. Local observed durations ranged from roughly 0.006 to 0.56 seconds, using in-process TestClient transport and shared process caches. These are smoke-run measurements, not network latency, throughput, p95 or load-test guarantees. First/warm labels refer to that endpoint's first and second call within the run; earlier calls may already have warmed shared dependencies.

The backend suite emits one upstream TestClient/httpx deprecation warning. It does not change the pinned environment or test outcome. No dependency upgrades were made merely to remove the warning.

Docker is unavailable on the authoring machine. GitHub Actions provides Linux production-container verification: digest-pinned image builds, read-only/non-root runtime, proxy API reproduction, and the same 24 dashboard tests against compiled assets. A separate CI job rebuilds historical evidence on Linux and compares numerical results with the frozen snapshot. Inspect the [Actions checks](https://github.com/Mehaanifold/Quantech/actions) for the exact commit; a local pass does not stand in for container results.

No public hosting has been provisioned. Integrity readiness is separate from source freshness and production approval. The classifier remains experimental and uncalibrated; scientific limitations are retained in [LIMITATIONS.md](LIMITATIONS.md).

## Subsequent calibration research validation

The calibration follow-up adds a separate research candidate, nested chronological evaluation, protocol-bound API/UI, future capture/scoring controls and source-backed results. The current checks cover 189 backend cases and 26 dashboard browser tests. The serving verifier now adds candidate status and probability reproduction, for 26 recorded calls across 20 endpoint paths. Original Phase 10 measurements above describe that earlier release; the current verification JSON supersedes its timing snapshot.

Calibration development selection favors logistic temperature/class-bias scaling, but improvement is not established on the reused later audit. Existing history cannot supply an untouched final score. The locked future protocol currently reports pending and zero new sessions. See [the calibration guide](CALIBRATION_AND_FINAL_EVALUATION.md).

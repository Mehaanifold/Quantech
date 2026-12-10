"""Reproduce past-fitted regime evidence and real-data simulation/replay examples."""

import json
from importlib.metadata import version

import yaml

from quantech.config import ROOT
from quantech.data.frozen import frozen_panel
from quantech.fingerprints import text_sha256
from quantech.regimes.service import build_regimes


def main() -> None:
    folder = ROOT / "artifacts/phase8"
    folder.mkdir(exist_ok=True)
    prices, _ = frozen_panel()
    config = yaml.safe_load((ROOT / "config/phase8.yaml").read_text(encoding="utf-8"))
    print("Fitting past-only market-regime blocks", flush=True)
    report = build_regimes(prices, config)
    snapshot = json.loads((ROOT / "artifacts/backtest/snapshot.json").read_text(encoding="utf-8"))
    sources = list(snapshot["input_hashes"]) + ["artifacts/backtest/prices.json", "artifacts/backtest/snapshot.json",
                "config/phase8.yaml", "backend/quantech/data/frozen.py", "backend/quantech/regimes/hmm.py",
                "backend/quantech/regimes/service.py", "scripts/build_phase8.py"]
    report["input_hashes"] = {source: text_sha256(ROOT / source) for source in sources}
    report["library_versions"] = {name: version(name) for name in ("numpy", "pandas", "scipy", "scikit-learn")}
    from quantech.api.phase8 import RegimeReport, SimulationRequest, ReplayRequest, research_options, simulate_portfolio, replay_portfolio
    validated = RegimeReport.model_validate(report)
    (folder / "regimes.json").write_text(validated.model_dump_json(indent=2), encoding="utf-8")
    options = research_options()
    simulation_request = SimulationRequest(positions_inr=options.example_positions_inr, as_of=options.as_of)
    simulations = simulate_portfolio(simulation_request)
    replay_request = ReplayRequest(positions_inr=options.example_positions_inr, as_of=options.as_of, event_id="covid_crash_2020")
    replay = replay_portfolio(replay_request)
    for name, model in (("research_options", options), ("simulation_request", simulation_request),
                        ("simulation", simulations), ("replay_request", replay_request), ("replay", replay)):
        (ROOT / "contracts" / (name + ".json")).write_text(model.model_dump_json(indent=2), encoding="utf-8")
    summary = {"regime_methods": {method: sum(p.method == method for p in validated.points)
                                  for method in ("hmm_filtered", "rule_fallback", "unavailable")},
               "simulation_comparison": [{"method": r.method, "terminal_var_95": r.terminal_var_95,
                                           "terminal_cvar_95": r.terminal_cvar_95, "probability_loss": r.probability_loss}
                                          for r in simulations.results],
               "covid_replay_return": replay.portfolio_return,
               "replay_coverage": [{"event_id": event.id, "status": result.status, "reason": result.reason,
                                    "portfolio_return": result.portfolio_return}
                                   for event in options.events
                                   for result in [replay_portfolio(ReplayRequest(positions_inr=options.example_positions_inr,
                                                                               as_of=options.as_of, event_id=event.id))]],
               "caveat": "Observed model differences on a fixed snapshot; no assumption that bootstrap tails must be larger."}
    (folder / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()

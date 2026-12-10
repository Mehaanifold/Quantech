"""Save real-snapshot optimizer and search examples for contracts and review."""

from pathlib import Path

from quantech.api.rebalancing import (
    CounterfactualRequest, RebalanceRequest, allocation_options, counterfactual, recommend,
)

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    folder = ROOT / "contracts"
    options = allocation_options()
    (folder / "allocation_options.json").write_text(options.model_dump_json(indent=2))
    weights = options.examples["Diversified"]
    request = RebalanceRequest(weights=weights)
    (folder / "recommend_request.json").write_text(request.model_dump_json(indent=2))
    (folder / "recommend.json").write_text(recommend(request).model_dump_json(indent=2))
    for name, example in options.examples.items():
        outcome = counterfactual(CounterfactualRequest(weights=example))
        (folder / ("counterfactual_" + name.lower().replace("-", "_") + ".json")).write_text(outcome.model_dump_json(indent=2))
    # Explicitly relax the covariance ceiling while retaining Low's weight caps.
    request_cf = CounterfactualRequest(weights=weights, target_tier="Low", max_volatility=0.18)
    (folder / "counterfactual_request.json").write_text(request_cf.model_dump_json(indent=2))
    (folder / "counterfactual.json").write_text(counterfactual(request_cf).model_dump_json(indent=2))


if __name__ == "__main__":
    main()

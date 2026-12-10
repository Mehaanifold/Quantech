"""Snapshot illustrative governance contracts; runtime reviews always use today's server date."""

from quantech.api.governance import GovernanceRequest, governance_status, portfolio_governance
from quantech.config import ROOT


def main() -> None:
    status = governance_status()
    if status.source_as_of is None:
        raise ValueError("Review valid source evidence before exporting examples.")
    request = GovernanceRequest(positions_inr={"TCS.NS": 60000, "HDFCBANK.NS": 40000}, as_of=status.source_as_of)
    for name, model in (("governance_status", status), ("governance_request", request),
                        ("governance_assessment", portfolio_governance(request))):
        (ROOT / "contracts" / (name + ".json")).write_text(model.model_dump_json(indent=2), encoding="utf-8")
    print("Governance examples reviewed on", status.checked_on, flush=True)


if __name__ == "__main__":
    main()

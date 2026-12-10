from datetime import date

import pytest
from pydantic import ValidationError

from quantech.api.schemas import Portfolio


@pytest.mark.parametrize("weights", [{}, {"A": -1, "B": 2}, {"A": 0.5}, {"A": float("nan")}])
def test_reject_invalid_canonical_weights(weights):
    with pytest.raises(ValidationError):
        Portfolio(weights=weights, as_of=date(2026, 12, 9), snapshot_id="snapshot")


def test_valid_canonical_portfolio():
    assert Portfolio(weights={"A": 1}, as_of=date(2026, 12, 9),
                     snapshot_id="snapshot", value_inr=100).value_inr == 100

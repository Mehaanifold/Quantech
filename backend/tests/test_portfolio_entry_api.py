import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from quantech.api.main import app
from quantech.api.portfolios import entry_options
from quantech.config import ROOT

client = TestClient(app)
AS_OF = "2026-12-09"


def preview(mode, holdings, **extra):
    return client.post("/portfolio/preview", json={"mode": mode, "as_of": AS_OF, "holdings": holdings, **extra})


def test_manual_quantities_reconcile_values_weights_and_canonical_identity():
    rows = [{"ticker": " tcs.ns ", "quantity": "2.5", "price_inr": "1234.56"},
            {"ticker": "HDFCBANK.NS", "quantity": "3", "price_inr": "2000"}]
    result = preview("quantity", rows)
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["value_inr"] == pytest.approx(float(Decimal("2.5") * Decimal("1234.56") + 6000))
    assert data["positions_inr"] == {"HDFCBANK.NS": 6000, "TCS.NS": 3086.4}
    assert sum(data["weights"].values()) == pytest.approx(1)
    assert data["holdings"][1]["quantity"] == 2.5
    assert data["valuation_basis"] == "user_supplied"
    reordered = preview("quantity", rows[::-1]).json()
    assert reordered == data


def test_csv_bom_crlf_quoted_fields_and_manual_have_same_identity():
    text = '\ufeff TICKER , Quantity , price_inr\r\n"tcs.ns",2.5,1234.56\r\n\r\nHDFCBANK.NS,3,2000\r\n'
    csv = client.post("/portfolio/import/csv", json={"csv_text": text, "as_of": AS_OF})
    manual = preview("quantity", [{"ticker": "TCS.NS", "quantity": 2.5, "price_inr": "1234.56"},
                                  {"ticker": "HDFCBANK.NS", "quantity": 3, "price_inr": 2000}])
    assert csv.status_code == 200, csv.text
    assert csv.json() == manual.json()


def test_weights_preserve_exact_capital_and_normalize_rounded_total():
    result = preview("weight", [{"ticker": t, "weight_percent": "33.3333333"}
                                for t in ("TCS.NS", "INFY.NS", "GOLDBEES.NS")], portfolio_value_inr="100000.01")
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["value_inr"] == 100000.01
    assert sum(data["positions_inr"].values()) == pytest.approx(100000.01)
    assert sum(data["weights"].values()) == pytest.approx(1)
    assert preview("weight", [{"ticker": "TCS.NS", "weight_percent": 90}], portfolio_value_inr=100).status_code == 422
    assert preview("weight", [{"ticker": "TCS.NS", "weight_percent": 100}]).status_code == 422


@pytest.mark.parametrize("text,expected", [
    ("ticker,value_inr\nTCS.NS,1\n tcs.ns ,2\n", "Duplicate"),
    ("ticker,value_inr\nUNKNOWN,1\n", "Unsupported"),
    ("ticker,value_inr\nTCS.NS,-1\n", "greater"),
    ("ticker,value_inr\nTCS.NS,NaN\n", "finite"),
    ("ticker,value_inr\nTCS.NS,Infinity\n", "finite"),
    ('ticker,value_inr\nTCS.NS,"100,000"\n', "decimal"),
    ("ticker,value_inr\nTCS.NS,1,2\n", "Column count"),
    ("ticker,value_inr,value_inr\nTCS.NS,1,2\n", "header"),
    ('ticker,value_inr\n"TCS.NS,1\n', "Malformed"),
    ("ticker,value_inr\n\n", "no holdings"),
    ("ticker,value_inr\nTCS.NS,=1+1\n", "decimal"),
])
def test_csv_rejects_invalid_rows_without_partial_success(text, expected):
    result = client.post("/portfolio/import/csv", json={"csv_text": text, "as_of": AS_OF})
    assert result.status_code == 422, result.text
    assert expected.lower() in result.text.lower()
    assert "portfolio_id" not in result.json()


def test_csv_reports_original_line_numbers_with_blank_lines():
    result = client.post("/portfolio/import/csv", json={"csv_text": "ticker,value_inr\nTCS.NS,100\n\n tcs.ns ,50\n", "as_of": AS_OF})
    assert result.status_code == 422
    assert result.json()["detail"]["issues"][0]["row"] == 4


def test_limits_overflow_mixed_modes_and_extra_columns_are_rejected():
    assert preview("quantity", [{"ticker": "TCS.NS", "quantity": "1e15", "price_inr": "1e15"}]).status_code == 422
    assert preview("value", [{"ticker": "TCS.NS", "value_inr": 10, "quantity": 1}]).status_code == 422
    assert preview("value", [{"ticker": "TCS.NS", "value_inr": 0}]).status_code == 422
    assert preview("value", [{"ticker": "TCS.NS", "value_inr": 10}], portfolio_value_inr=100).status_code == 422
    assert preview("value", [{"ticker": "TCS.NS", "value_inr": 1}] * 26).status_code == 422
    assert client.post("/portfolio/import/csv", json={"csv_text": "x" * 65537, "as_of": AS_OF}).status_code == 422
    assert client.post("/portfolio/import/csv", json={"csv_text": "é" * 40000, "as_of": AS_OF}).status_code == 422


def test_unsupported_model_sleeve_and_other_date_are_preserved_and_flagged():
    data = preview("value", [{"ticker": "TCS.NS", "value_inr": 60}, {"ticker": "LIQUIDBEES.NS", "value_inr": 40}]).json()
    assert not data["model_compatible"]
    assert data["unsupported_model_assets"] == ["LIQUIDBEES.NS"]
    assert data["positions_inr"]["LIQUIDBEES.NS"] == 40
    assert data["weights"]["TCS.NS"] == .6
    result = client.post("/portfolio/current-risk", json={"positions_inr": data["positions_inr"], "as_of": AS_OF})
    assert result.status_code == 422
    body = {"mode": "value", "as_of": "2026-12-08", "holdings": [{"ticker": "TCS.NS", "value_inr": 100}]}
    other = client.post("/portfolio/preview", json=body).json()
    assert other["as_of"] == "2026-12-08" and not other["snapshot_date_compatible"]


def test_applied_weights_and_capital_flow_through_existing_apis():
    data = preview("value", [{"ticker": "TCS.NS", "value_inr": 30000}, {"ticker": "HDFCBANK.NS", "value_inr": 20000}]).json()
    risk = client.post("/portfolio/current-risk", json={"positions_inr": data["positions_inr"], "as_of": data["as_of"]})
    assert risk.status_code == 200, risk.text
    assert risk.json()["weights"]["TCS.NS"] == .6
    assert risk.json()["portfolio_value_inr"] == 50000
    classification = client.post("/portfolio/classify", json={"weights": data["weights"], "as_of": data["as_of"]})
    assert classification.status_code == 200
    assert classification.json()["features"]["hhi"] == pytest.approx(.6**2 + .4**2)
    stress = client.post("/stress/sectors", json={"positions_inr": data["positions_inr"], "shocks": {"it": -.3}})
    assert stress.json()["mapped_pnl_inr"] == -9000
    liquidity = client.post("/portfolio/liquidity", json={"positions_inr": data["positions_inr"], "as_of": AS_OF})
    assert liquidity.json()["portfolio_value_inr"] == 50000


def test_entry_contract_fixture():
    assert entry_options().model_dump(mode="json") == json.loads((ROOT / "contracts/portfolio_entry_options.json").read_text(encoding="utf-8"))

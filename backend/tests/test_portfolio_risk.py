import unittest

from quantech.risk.liquidity import analyze_liquidity
from quantech.stress.sectors import SCENARIOS, sector_crash


class PortfolioRiskTests(unittest.TestCase):
    def test_liquidity_reconciles_known_zero_and_missing(self):
        result = analyze_liquidity(
            {"A": 150, "B": 40, "C": 10},
            {"A": [100, 200], "B": [0, 0], "C": [None, 100]},
            window=2, horizon_days=2,
        )
        self.assertEqual(result["holdings"]["A"]["days_to_exit"], 10)
        self.assertEqual(result["holdings"]["B"]["status"], "zero_capacity")
        self.assertEqual(result["estimated_sellable_inr"], 30)
        self.assertEqual(result["known_unsold_inr"], 160)
        self.assertEqual(result["unknown_inr"], 10)

    def test_volume_stress_extends_exit(self):
        result = analyze_liquidity({"A": 100}, {"A": [100]}, window=1, volume_multiplier=0.5)
        self.assertEqual(result["holdings"]["A"]["days_to_exit"], 20)

    def test_combined_shock_reconciles_lookthrough(self):
        result = sector_crash(
            {"bank": 100, "fund": 200},
            {"bank": {"banking": 1}, "fund": {"banking": 0.5, "it": 0.5}},
            SCENARIOS["combined_sector_crash"],
        )
        self.assertEqual(result["sector_pnl_inr"], {"banking": -60, "it": -25})
        self.assertEqual(result["post_shock_value_inr"], 215)
        self.assertEqual(result["portfolio_return"], -85 / 300)

    def test_unmapped_position_prevents_full_portfolio_estimate(self):
        result = sector_crash({"oil": 100, "fund": 50}, {"oil": {"oil_and_gas": 1}},
                              SCENARIOS["oil_and_gas_equity_crash"])
        self.assertEqual(result["mapped_pnl_inr"], -35)
        self.assertEqual(result["unknown_inr"], 50)
        self.assertIsNone(result["portfolio_return"])

    def test_invalid_sector_map_rejected(self):
        with self.assertRaises(ValueError):
            sector_crash({"a": 10}, {"a": {"banking": 0.8}}, {"banking": -0.3})

import json
import unittest
from pathlib import Path

from economics import evaluate, validate_settings


class EconomicsTests(unittest.TestCase):
    def setUp(self):
        self.settings = json.loads(Path(__file__).with_name("settings.json").read_text())
        self.offer = dict(id="1", gpu="RTX 4090", kind="on-demand", power_w=450,
                          price_hour=.10, down_gb=.05, up_gb=.20, flags=[])

    def test_pearl_fill_and_unit_cost(self):
        # In six hours the card accrues 0.75 coins, of which 0.25 can sell at $2.
        self.settings.update(productive=1, sell_fee=.01)
        market = dict(coins_per_unit_day=3 / 288.9, bids=[(2, .25), (1, 3)])
        row = evaluate(self.offer, "PRL", market, self.settings)
        self.assertAlmostEqual(row["coins_day"], 3)
        self.assertAlmostEqual(row["total_hour"], .12)
        self.assertAlmostEqual(row["cost_coin"], .96)
        self.assertAlmostEqual(row["sale_coin"], 1.32)
        self.assertAlmostEqual(row["revenue_hour"], 3.96 / 24)
        self.assertAlmostEqual(row["daily_profit"], 1.08)
        self.assertAlmostEqual(row["payback_minutes"], .12 / (.165 - .1) * 60)
        self.assertEqual(row["state"], "positive")

    def test_pool_adjusted_qtc_yield_reserves_each_cost_once(self):
        market = dict(coins_per_unit_day=.05, bids=[(2, 1)])
        row = evaluate(self.offer, "QTC", market, self.settings)
        self.assertAlmostEqual(row["coins_day"], 1.48 * .05 * .95 * .975)
        self.assertAlmostEqual(row["sale_coin"], 2 * .996)
        self.assertEqual(row["state"], "negative")
        self.assertIsNone(row["payback_minutes"])

    def test_pricing_requires_adequate_visible_depth(self):
        market = dict(coins_per_unit_day=.05, bids=[(2, .0001)])
        row = evaluate(self.offer, "QTC", market, self.settings)
        self.assertEqual(row["state"], "unknown")
        self.assertGreater(row["cost_coin"], 0)
        self.assertIsNone(row["sale_coin"])
        self.assertIsNone(row["profit_hour"])

    def test_depth_matches_the_rental_horizon(self):
        market = dict(coins_per_unit_day=1 / 288.9, bids=[(20, 1.1)])
        self.settings.update(productive=1, average_hours=48)
        row = evaluate(self.offer, "PRL", market, self.settings)
        self.assertEqual(row["state"], "unknown")
        self.offer["max_hours"] = 4
        market["bids"] = [(20, .17)]
        row = evaluate(self.offer, "PRL", market, self.settings)
        self.assertEqual(row["state"], "positive")
        self.assertAlmostEqual(row["sale_coin"], 20 * .996)

    def test_profile_matches_the_power_available(self):
        market = dict(coins_per_unit_day=.01, bids=[(2, 10)])
        self.offer["power_w"] = 320
        self.assertEqual(evaluate(self.offer, "PRL", market, self.settings)["hashrate"], 280)
        self.offer["power_w"] = 319
        self.assertEqual(evaluate(self.offer, "PRL", market, self.settings)["state"], "unknown")

    def test_short_contract_must_recover_transfer_sooner(self):
        market = dict(coins_per_unit_day=.02, bids=[(1, 10)])
        self.offer["max_hours"] = .5
        row = evaluate(self.offer, "PRL", market, self.settings)
        self.assertAlmostEqual(row["total_hour"], .34)
        self.assertEqual(row["session_hours"], .5)
        self.assertEqual(row["state"], "negative")
        self.offer["max_hours"] = 0
        self.assertEqual(evaluate(self.offer, "PRL", market, self.settings)["state"], "unknown")

    def test_reject_nonfinite_and_boolean_assumptions(self):
        for v in [float("nan"), float("inf"), False, -1, 1.1]:
            with self.subTest(v=v), self.assertRaises(ValueError):
                validate_settings(dict(self.settings, productive=v))


if __name__ == "__main__":
    unittest.main()

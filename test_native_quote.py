import math
import os
from pathlib import Path
import random
import unittest
from unittest.mock import patch

from economics import evaluate_batch
import native_quote as quote


COMMON = dict(unit="TH/s", pool_rate=24, productive=1, miner_fee=0, sale_fee=0)


class QuoteTests(unittest.TestCase):
    def variants(self, rows, bids, **kwargs):
        arguments = COMMON | kwargs
        expected = quote.quote_batch(rows, bids, **arguments, backend="python")
        if quote.backend_name() == "native":
            actual = quote.quote_batch(rows, bids, **arguments, backend="native")
            for left, right in zip(expected, actual, strict=True):
                self.assertEqual(left.status, right.status)
                for a, b in zip(left[1:], right[1:]):
                    if a is None or b is None:
                        self.assertEqual(a, b)
                    else:
                        self.assertTrue(math.isclose(a, b, rel_tol=1e-13, abs_tol=1e-13), (left, right))
        return expected

    def test_depth_is_per_scenario_and_requires_the_entire_lot(self):
        results = self.variants([(1, 1, .25, 1), (1, 1, .25, 1), (1, 1, .25, 2)], [(3, .25), (1, .75)])
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0].revenue_hour, 1.5)
        self.assertEqual(results[0].profit_hour, .25)
        self.assertEqual(results[0].payback_minutes, 30.)
        unavailable = results[2]
        self.assertEqual(unavailable.status, quote.INSUFFICIENT_DEPTH)
        self.assertEqual(unavailable.cost_coin, 1.125)
        # The old relative epsilon would forgive half a coin missing at this scale.
        large = self.variants([(1e12, .1, 0., 1)], [(2, 1e12-.5)])
        self.assertEqual(large[0].status, quote.INSUFFICIENT_DEPTH)
        exact = self.variants([(1e12, .1, 0., 1)], [(2, 1e12)])
        self.assertEqual(exact[0].status, quote.OK)

    def test_tiny_early_bids_count_toward_a_large_full_lot(self):
        early = [(20-i, .0625) for i in range(8)]
        rows = [(1e15, 0., 0., 1)]
        full = early + [(1, 1e15-.5)]
        self.assertEqual(self.variants(rows, full)[0].status, quote.OK)
        self.assertIsNotNone(quote.bid_proceeds(full, 1e15))
        short = early + [(1, 1e15-.625)]
        self.assertEqual(self.variants(rows, short)[0].status, quote.INSUFFICIENT_DEPTH)
        self.assertIsNone(quote.bid_proceeds(short, 1e15))

    def test_finite_domain_checks_and_per_record_errors(self):
        good = (1, .5, .5, 2)
        bad = [(False, 1, 1, 1), (1., float("nan"), 1, 1), (1, 1, -1, .5), (1, .1, 0., 0.)]
        result = self.variants([good, *bad, (1e308, .1, 0., 24), good], [(1, 10)])
        self.assertEqual([q.status for q in result], [quote.OK, *([quote.INVALID_OFFER]*4), quote.NUMERIC_RANGE, quote.OK])
        for changes in ({"unit": "T/s"}, {"pool_rate": 0}, {"productive": 0}, {"miner_fee": 1}, {"sale_fee": -.001}):
            self.assertEqual(self.variants([good], [(1, 1)], **changes)[0].status, quote.INVALID_MARKET)
        for book in ([(1, 1),(1, 2)], [(1, 1),(2, 2)], [(2, float("inf"))], [(0, 1)], [(1,)], [(1, True)]):
            self.assertEqual(self.variants([good], book)[0].status, quote.INVALID_BOOK)
        self.assertEqual(self.variants([good], [])[0].status, quote.INSUFFICIENT_DEPTH)
        self.assertEqual(self.variants([], []), [])

    def test_deterministic_partial_and_full_depth_parity(self):
        rng = random.Random(99377)
        bids = [(12-i*.12, rng.uniform(.2, 3)) for i in range(75)]
        rows = [(rng.uniform(.01, 140), rng.uniform(.001, 2), rng.uniform(0, 3), rng.uniform(.1, 30))
                for _ in range(150)]
        results = self.variants(rows, bids, pool_rate=6.2, productive=.95, miner_fee=.025, sale_fee=.004)
        self.assertEqual({r.status for r in results}, {quote.OK, quote.INSUFFICIENT_DEPTH})

    def test_native_explicit_path_does_not_silently_switch_backend(self):
        missing = str(Path(__file__).resolve().with_name("no-such-library"))
        with patch.dict(os.environ, {"RYS_QUOTE_LIBRARY": missing}):
            with self.assertRaisesRegex(RuntimeError, "Cannot load"):
                quote.quote_batch([], [], **COMMON)
            self.assertEqual(quote.quote_batch([], [], **COMMON, backend="python"), [])

    def test_scanner_batch_preserves_order_and_reason_rows(self):
        settings = dict(average_hours=6, productive=.95, qtc_miner_fee=.025,
                        download_gb=2, upload_gb=.1, sell_fee=.004)
        offer = dict(id="1", gpu="RTX 5090", kind="on-demand", power_w=575,
                     price_hour=.1, down_gb=.1, up_gb=.1, flags=[])
        offers = [offer, {**offer, "id":"2", "max_hours":0}, {**offer,"id":"3","power_w":30},
                  {**offer,"id":"4","flags":["unverified"]}]
        market = dict(coin="PRL", coins_per_unit_day=.01, bids=[(2, 10)])
        reference = evaluate_batch(offers, "PRL", market, settings, backend="python")
        self.assertEqual([r["id"] for r in reference], ["1","2","3","4"])
        self.assertEqual([r["state"] for r in reference], ["positive","unknown","unknown","unknown"])
        if quote.backend_name() == "native":
            self.assertEqual(evaluate_batch(offers, "PRL", market, settings, backend="native"), reference)

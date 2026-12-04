import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import rentals


class TestVastOffers(unittest.TestCase):
    def get_snapshot(self, rows, kind="on-demand", truncated=False):
        def respond(url):
            query = json.loads(parse_qs(urlparse(url).query)["q"][0])
            self.assertEqual(query["type"], "bid" if kind == "interruptible" else "on-demand")
            self.assertEqual(query["allocated_storage"], 8)
            return json.dumps({"offers": rows, "truncated": truncated}).encode(), {
                "date": "Fri, 04 Dec 2026 21:50:00 GMT",
            }

        with patch.object(rentals, "fetch", side_effect=respond):
            return rentals.get_offers("RTX 5090", kind)

    def setUp(self):
        self.row = {
            "id": 17, "gpu_name": "RTX 5090", "num_gpus": 1, "verification": "verified",
            "rentable": True, "rented": False, "gpu_ram": 32607, "reliability": .99,
            "gpu_frac": .125, "dph_total": .123, "min_bid": .12, "dph_base": .12,
            "storage_total_cost": .003, "inet_up_cost": .004, "inet_down_cost": .003,
            "gpu_max_power": 575, "cpu_cores_effective": 16, "inet_up": 501, "inet_down": 1000,
        }

    def test_one_physical_card_from_multi_gpu_host_uses_total_bid_quote(self):
        snapshot = self.get_snapshot([self.row], kind="interruptible")
        [offer] = snapshot["offers"]
        self.assertEqual(offer["price_hour"], .123)
        self.assertEqual(offer["min_bid"], .12)
        self.assertEqual((offer["up_gb"], offer["down_gb"]), (.004, .003))
        self.assertFalse(snapshot["complete"])

    def test_unavailable_partial_data_does_not_appear_as_free_bandwidth(self):
        broken = dict(self.row, id=18, inet_up_cost=None)
        slow = dict(self.row, id=19, inet_up=0, gpu_max_power=None)
        wrong_card = dict(self.row, id=20, gpu_ram=24564)
        snapshot = self.get_snapshot([broken, wrong_card, slow])
        self.assertEqual([o["id"] for o in snapshot["offers"]], ["19"])
        self.assertEqual(len(snapshot["offers"][0]["flags"]), 2)
        self.assertIsNone(snapshot["offers"][0]["min_bid"])
        self.assertFalse(snapshot["complete"])

    def test_only_empty_untruncated_query_can_confirm_no_matching_offers(self):
        self.assertFalse(self.get_snapshot([], truncated=True)["complete"])
        self.assertTrue(self.get_snapshot([])["complete"])

    def test_rental_hours_bound_uses_shorter_remaining_term(self):
        base = self.get_snapshot([self.row])
        t = base["observed_at"]
        self.assertEqual(base["offers"][0]["rental_observed_at"], t)
        self.assertIsNone(base["offers"][0]["max_hours"])
        samples = [
            ({"duration": 3600, "end_date": t + 7200}, 1),
            ({"duration": 7200, "end_date": t + 1800}, .5),
            ({"end_date": t - 10}, 0),
            ({"duration": 90}, .025),
        ]
        for extra, hours in samples:
            with self.subTest(extra=extra):
                snapshot = self.get_snapshot([dict(self.row, **extra)])
                self.assertEqual(snapshot["offers"][0]["max_hours"], hours)


if __name__ == "__main__":
    unittest.main()

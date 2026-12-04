import json
import time
import unittest
from datetime import datetime, timezone
from email.utils import formatdate
from unittest.mock import patch

import markets


class MarketFeedTests(unittest.TestCase):
    def setUp(self):
        markets._order_rules.cache_clear()
        self.addCleanup(markets._order_rules.cache_clear)
        self.now = int(time.time())
        self.headers = {"date": formatdate(self.now, usegmt=True)}
        iso = datetime.fromtimestamp(self.now, timezone.utc).isoformat()
        self.data = {
            markets.PERYN: {
                "network": "mainnet", "algorithm": "pearlhash", "coin": "PEARL", "unit": "MAC/s",
                "updatedAt": iso, "fees": {"fpps": {"open": True, "prlPerPhDay": 10}},
                "payouts": {"minimumPrl": "1.2", "schedule": "every 2 hours", "coinbaseMaturityBlocks": 100},
            },
            markets.KRAKEN: {"error": [], "result": {"PEARLUSD": {
                "bids": [["2", "5", self.now], ["1.8", "18", self.now - 1000]],
                "asks": [["2.1", "2", self.now]],
            }}},
            markets.KRYPTEX_REVENUE: 0.05,
            markets.KRYPTEX_INFO: {"ticker": "qtc", "modes": ["prop"], "commission": {"PROP": 0.02},
                                   "minpay": 0.1, "defpay": 0.2, "blocks_for_maturation": 50, "block_time": 12},
            markets.KRAKEN_PAIR: {"error": [], "result": {"PEARLUSD": {"wsname": "PEARL/USD",
                "status": "online", "ordermin": "3", "costmin": "0.5", "lot_decimals": 5}}},
            markets.BIGONE_PAIRS: {"code": 0, "data": [{"name": "QTC-USDT", "base_asset": {"name": "Quantus"},
                "quote_asset": {"symbol": "USDT"}, "min_quote_value": "10", "base_scale": 3}]},
            markets.KRYPTEX_BLOCKS: {"results": [{"date": self.now}]},
            markets.BIGONE_DEPTH: {"code": 0, "data": {"asset_pair_name": "QTC-USDT",
                "bids": [{"price": "50", "quantity": "0.2"}], "asks": [{"price": "51"}]}},
            markets.BIGONE_TRADES: {"code": 0, "data": [{"created_at": iso}]},
        }
        mock = patch.object(markets, "fetch", side_effect=self.fetch)
        mock.start()
        self.addCleanup(mock.stop)

    def fetch(self, url, timeout):
        return json.dumps(self.data[url]).encode(), self.headers.copy()

    def test_unit_and_fee_conversion(self):
        pearl = markets.get_market("PRL")
        self.assertEqual(pearl["coins_per_unit_day"], 0.01)
        self.assertEqual(pearl["bids"], [[2, 5], [1.8, 18]])
        quantus = markets.get_market("QTC")
        self.assertAlmostEqual(quantus["coins_per_unit_day"], 0.049)
        self.assertEqual(quantus["bids"], [[50, 0.2]])

    def test_fresh_http_headers_cannot_revive_old_exchange_prints(self):
        self.data[markets.BIGONE_TRADES]["data"][0]["created_at"] = "2020-01-01T00:00:00Z"
        with self.assertRaisesRegex(ValueError, "freshness"):
            markets.get_market("QTC")

    def test_old_cached_http_response_is_rejected(self):
        self.headers["age"] = "3600"
        with self.assertRaisesRegex(ValueError, "freshness"):
            markets.get_market("PRL")

    def test_closed_scheme_and_missing_source_do_not_return_zero(self):
        self.data[markets.PERYN]["fees"]["fpps"]["open"] = False
        with self.assertRaisesRegex(ValueError, "PPS\\+ unavailable"):
            markets.get_market("PRL")
        del self.data[markets.KRYPTEX_REVENUE]
        with self.assertRaisesRegex(ValueError, "unavailable"):
            markets.get_market("QTC")

    def test_crossed_order_book_is_rejected(self):
        self.data[markets.KRAKEN]["result"]["PEARLUSD"]["bids"][0][0] = "2.1"
        with self.assertRaisesRegex(ValueError, "crossed"):
            markets.get_market("PRL")

    def test_session_accrual_can_be_positive_but_unsellable(self):
        pearl = markets.get_market("PRL")
        text = markets.cash_timing({"coin": "PRL", "coins_day": 4.4}, pearl, 6)
        self.assertIn("1.1 PRL in 6 h", text)
        self.assertIn("below pool payout, below order minimum", text)
        qtc = markets.get_market("QTC")
        # 0.1999 QTC rounds down to 0.199 at the venue, worth 9.95 at the bid.
        text = markets.cash_timing({"coin": "QTC", "coins_day": .7996}, qtc, 6)
        self.assertIn("below pool payout, below order minimum", text)
        text = markets.cash_timing({"coin": "QTC", "coins_day": .8}, qtc, 6)
        self.assertIn("size clears minima", text)
        self.assertEqual(qtc["settlement"]["maturity_blocks"], 50)

    def test_missing_order_rules_do_not_erase_estimated_accrual(self):
        del self.data[markets.KRAKEN_PAIR]
        pearl = markets.get_market("PRL")
        self.assertEqual(pearl["coins_per_unit_day"], 0.01)
        text = markets.cash_timing({"coin": "PRL", "coins_day": 12.5}, pearl, 6)
        self.assertIn("order rules unknown", text)

    def test_confirmed_wrong_underlying_cannot_produce_a_quote(self):
        self.data[markets.BIGONE_PAIRS]["data"][0]["base_asset"]["name"] = "Qubitcoin"
        with self.assertRaisesRegex(ValueError, "asset identity"):
            markets.get_market("QTC")

    def test_halted_pair_and_wrong_market_cannot_produce_a_quote(self):
        pair = self.data[markets.KRAKEN_PAIR]["result"]["PEARLUSD"]
        pair["status"] = "cancel_only"
        with self.assertRaisesRegex(ValueError, "cancel_only"):
            markets.get_market("PRL")
        pair.update(status="online", wsname="OTHER/USD")
        with self.assertRaisesRegex(ValueError, "market identity"):
            markets.get_market("PRL")

    def pps_fixtures(self, coin):
        name, algorithm, witness_url = markets.PPS_MARKETS[coin]
        slug = coin.lower()
        info = {"ticker": slug, "name": name, "algo": algorithm, "fee_type": "PPS+",
                "directMining": True, "valid": 15, "workers": 4, "hashrate": 2000,
                "modes": ["pps"], "commission": {"PPS+": .01}, "block_time": 60,
                "height": 100, "minpay": 1, "defpay": 10}
        self.data[f"{markets.KRYPTEX}/{slug}/api/v1/pool/info"] = info
        self.data[f"{markets.KRYPTEX}/api/v1/daily-revenue/{slug}?hashrate=1000000"] = 2.5
        node = {"name": f"{slug}_pplns", "height": 101, "lastBeat": self.now}
        self.data[witness_url] = {"nodes": [node], "config": {"coin": "Conflux"},
                                  "lastblock": {"height": 101, "timestamp": self.now}}
        pair = {"id": f"{coin}_USDT", "base": coin, "base_name": name, "quote": "USDT",
                "trade_status": "tradable", "type": "normal", "amount_precision": 2,
                "min_quote_amount": "1", "min_base_amount": "0.001"}
        self.data[f"{markets.GATE_SPOT}/currency_pairs/{coin}_USDT"] = pair
        book = {"bids": [["1", "3"], ["0.5", "4"]], "asks": [["1.1", "20"]],
                "current": self.now * 1000, "update": (self.now - 3) * 1000}
        self.data[f"{markets.GATE_SPOT}/order_book?currency_pair={coin}_USDT&limit=50&with_id=true"] = book
        return info, node, pair, book

    def test_kryptex_mh_rates_gate_depth_and_normalized_units(self):
        for coin in markets.PPS_MARKETS:
            self.pps_fixtures(coin)
            with self.subTest(coin=coin):
                market = markets.get_market(coin)
                self.assertAlmostEqual(market["coins_per_unit_day"], 2.475)
                self.assertEqual(market["bids"], [[1, 3], [.5, 4]])
                self.assertEqual(market["book_time"], self.now - 3)
                self.assertEqual(market["settlement"]["order_min_quote"], 1)

    def test_kryptex_pps_rejects_unverified_chain_or_dead_pool(self):
        info, node, _, _ = self.pps_fixtures("RVN")
        node["height"] = 20
        with self.assertRaisesRegex(ValueError, "chain height"):
            markets.get_market("RVN")
        node["height"] = 100
        info["valid"] = 0
        with self.assertRaisesRegex(ValueError, "valid pool shares"):
            markets.get_market("RVN")

    def test_gate_rejects_stale_book_and_incorrect_pair(self):
        _, _, pair, book = self.pps_fixtures("ERG")
        book["update"] = (self.now - 1800) * 1000
        with self.assertRaisesRegex(ValueError, "freshness"):
            markets.get_market("ERG")
        book["update"] = self.now * 1000
        pair["base_name"] = "Another asset"
        with self.assertRaisesRegex(ValueError, "identity"):
            markets.get_market("ERG")

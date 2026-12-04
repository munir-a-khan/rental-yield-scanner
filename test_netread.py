import gzip
import io
import unittest
from queue import LifoQueue
from unittest.mock import Mock, patch

import netread


class Reply(io.BytesIO):
    status = 200
    will_close = False

    def __init__(self, data, headers=None, status=200):
        super().__init__(data)
        self.headers = headers or {"Date": "first", "Content-Length": str(len(data))}
        self.status = status

    def getheaders(self):
        return self.headers.items()


class TestPublicReader(unittest.TestCase):
    def setUp(self):
        self.host = "api.kraken.com"
        self.url = "https://" + self.host + "/public"
        self.pool = LifoQueue(1)
        self.pool.put(None)
        self.connection = Mock()
        self.make = self.patch("http.client.HTTPSConnection", return_value=self.connection)
        self.patch("POOLS", {self.host: self.pool})
        self.patch("getproxies_environment", return_value={})

    def patch(self, name, *args, **kwargs):
        p = patch("netread." + name, *args, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def test_reuse_preserves_new_server_body_and_date(self):
        self.connection.getresponse.side_effect = [
            Reply(b"first"), Reply(gzip.compress(b"second"), {"Date": "new", "Content-Encoding": "gzip"}),
        ]
        self.assertEqual(netread.fetch(self.url)[0], b"first")
        self.assertEqual(netread.fetch(self.url), (b"second", {"date": "new", "content-encoding": "gzip"}))
        self.assertEqual(self.make.call_count, 1)
        self.assertEqual(self.connection.request.call_count, 2)
        self.assertEqual(self.connection.request.call_args.args[0], "GET")

    def test_reopens_idle_disconnected_socket_but_never_retries_rate_limit(self):
        self.connection.getresponse.side_effect = [Reply(b"ok"), netread.http.client.RemoteDisconnected(),
                                                   Reply(b"again"), Reply(b"", status=429)]
        netread.fetch(self.url)
        self.assertEqual(netread.fetch(self.url)[0], b"again")
        with self.assertRaisesRegex(RuntimeError, "429"):
            netread.fetch(self.url)
        self.assertEqual(self.make.call_count, 2)
        self.assertEqual(self.pool.qsize(), 1)

    def test_failed_responses_discard_socket_and_release_slot(self):
        self.patch("BODY_LIMIT", 100)
        self.connection.getresponse.side_effect = [
            Reply(gzip.compress(b"x" * 300), {"Content-Encoding": "gzip"}),
            Reply(b"x", {"Content-Length": "20"}),
            Reply(b"ok"),
        ]
        for message in ("decoded size", "Incomplete"):
            with self.assertRaisesRegex(ValueError, message):
                netread.fetch(self.url)
        self.assertEqual(netread.fetch(self.url)[0], b"ok")
        self.assertEqual(self.make.call_count, 3)

    def test_credentialed_or_non_public_redirects_are_rejected(self):
        for invalid in ("http://" + self.host, "https://name:pass@" + self.host, "https://localhost/"):
            with self.assertRaises(ValueError):
                netread.fetch(invalid)
        self.make.assert_not_called()
        self.connection.getresponse.return_value = Reply(b"", {"Location": "https://localhost/"}, status=302)
        with self.assertRaises(ValueError):
            netread.fetch(self.url)

    def test_wait_for_pool_slot_has_a_deadline(self):
        self.pool.get_nowait()
        with self.assertRaises(TimeoutError):
            netread.fetch(self.url, timeout=.01)
        self.make.assert_not_called()


if __name__ == "__main__":
    unittest.main()

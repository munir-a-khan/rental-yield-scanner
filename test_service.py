import http.client
import os
from pathlib import Path
import tempfile
from threading import Thread
import time
import unittest

from service import make_server


class DashboardServerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        self.dashboard = self.data / "dashboard.html"
        self.config = self.data / "settings.json"
        self.config.write_text('{"interval": 60}')
        self.server = make_server(("127.0.0.1", 0), self.dashboard, self.config)
        self.addCleanup(self.server.server_close)
        thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, path, method="GET"):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            connection.request(method, path)
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_health_requires_fresh_output_from_this_run(self):
        self.assertEqual(self.request("/healthz")[0], 503)
        self.dashboard.write_text("<!doctype html>ready")
        stamp = time.time() + 0.1
        os.utime(self.dashboard, (stamp, stamp))
        self.assertEqual(self.request("/healthz"), (200, b"OK\n"))
        self.assertEqual(self.request("/")[1], self.dashboard.read_bytes())
        self.assertEqual(self.request("/dashboard.html", "HEAD"), (200, b""))
        self.server.started_at -= 1000
        os.utime(self.dashboard, (stamp - 500, stamp - 500))
        self.assertEqual(self.request("/healthz")[0], 503)
        self.config.write_text('{"interval": 600}')
        self.assertEqual(self.request("/healthz")[0], 200)

    def test_only_dashboard_routes_read_a_file(self):
        for path in ("/history.sqlite3", "/settings.json", "/.env", "/data/", "/%2e%2e/secret"):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 404)
        self.dashboard.symlink_to(self.config)
        self.assertEqual(self.request("/")[0], 503)

"""Exercise a compiled external caller against a loopback HTTP fixture."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import subprocess
import sys
import threading


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        assert self.path == self.server.expected_path
        self.send_response(self.server.status)
        self.end_headers()
        self.wfile.write(b'{"fixture":true}')

    def log_message(self, *args):
        pass


with HTTPServer(("127.0.0.1", 0), Fixture) as server:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for status, exit_code, offset in [(200, 0, 0), (200, 0, 10), (503, 1, 0)]:
            server.status = status
            server.expected_path = "/api/v1/offers?coin=PRL&state=positive&limit=10"
            if offset:
                server.expected_path += f"&offset={offset}"
            run = subprocess.run([sys.argv[1], str(server.server_port), str(offset)], capture_output=True, timeout=10)
            assert run.returncode == exit_code and run.stdout == b'{"fixture":true}', run
    finally:
        server.shutdown()
        thread.join()

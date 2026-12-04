"""Exercise a compiled external caller against a loopback HTTP fixture."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import subprocess
import sys
import threading


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        assert self.path == "/api/v1/offers?coin=PRL&state=positive&limit=10"
        self.send_response(self.server.status)
        self.end_headers()
        self.wfile.write(b'{"fixture":true}')

    def log_message(self, *args):
        pass


with HTTPServer(("127.0.0.1", 0), Fixture) as server:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for status, exit_code in [(200, 0), (503, 1)]:
            server.status = status
            run = subprocess.run([sys.argv[1], str(server.server_port)], capture_output=True, timeout=10)
            assert run.returncode == exit_code and run.stdout == b'{"fixture":true}', run
    finally:
        server.shutdown()
        thread.join()

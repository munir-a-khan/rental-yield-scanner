"""Serve the local dashboard while supervising one scanner process."""

import json
import math
import os
import shutil
import signal
import stat
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread

from scanner_api import QueryError, SnapshotCache, SnapshotError, parse_query, query_snapshot, validate_query


APP_DIR = Path(__file__).resolve().parent


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.respond(send_body=True)

    def do_HEAD(self):
        self.respond(send_body=False)

    def respond(self, send_body):
        # Routes never map a user-supplied path to disk.
        path = self.path.partition("?")[0]
        if path.startswith("/api/"):
            self.api_response(path, send_body)
            return
        if path not in ("/", "/dashboard.html", "/healthz"):
            self.reply(404, b"Not found\n", send_body)
            return
        try:
            if self.server.report_file.is_symlink():
                raise OSError("Unexpected dashboard symlink")
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
            fd = os.open(self.server.report_file, flags)
        except OSError:
            self.reply(503, b"Waiting for a completed scan\n", send_body)
            return
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size == 0:
            os.close(fd)
            self.reply(503, b"Dashboard unavailable\n", send_body)
            return
        with os.fdopen(fd, "rb") as document:
            if path == "/healthz":
                age = time.time() - info.st_mtime
                try:
                    interval = float(json.loads(self.server.config_file.read_text())["interval"])
                except (OSError, TypeError, KeyError, ValueError):
                    self.reply(503, b"Invalid scan interval\n", send_body)
                    return
                fresh = (info.st_mtime >= self.server.started_at and
                         math.isfinite(interval) and interval > 0 and -5 <= age <= 2 * interval + 45)
                self.reply(200 if fresh else 503, b"OK\n" if fresh else b"Awaiting a fresh scan\n", send_body)
                return
            self.headers_for(200, "text/html; charset=utf-8", info.st_size)
            if send_body:
                shutil.copyfileobj(document, self.wfile)

    def api_response(self, path, send_body):
        if path == "/api/v1/openapi.json":
            try:
                if self.path.partition("?")[2]:
                    raise QueryError("Unsupported query parameter")
                spec = (APP_DIR / "openapi.json").read_bytes()
                self.headers_for(200, "application/json; charset=utf-8", len(spec))
                if send_body:
                    self.wfile.write(spec)
                return
            except OSError:
                self.api_error(503, "spec_unavailable", "API specification unavailable", send_body)
            except QueryError as exc:
                self.api_error(400, "invalid_query", str(exc), send_body)
            return
        routes = {f"/api/v1/{name}": name for name in ("status", "offers", "windows")}
        if path not in routes:
            self.api_error(404, "not_found", "Unknown API resource", send_body)
            return
        try:
            params = parse_query(self.path.partition("?")[2])
            validate_query(routes[path], params)
            result = query_snapshot(self.server.snapshots.read(), routes[path], params)
            self.json_reply(200, result, send_body)
        except QueryError as exc:
            self.api_error(400, "invalid_query", str(exc), send_body)
        except (OSError, SnapshotError):
            self.api_error(503, "snapshot_unavailable", "Waiting for a valid completed scan", send_body)

    def api_error(self, status, code, message, send_body):
        self.json_reply(status, {"schema_version": 1, "error": {"code": code, "message": message}}, send_body)

    def json_reply(self, status, result, send_body):
        data = json.dumps(result, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode("utf-8")
        self.headers_for(status, "application/json; charset=utf-8", len(data))
        if send_body:
            self.wfile.write(data)

    def reply(self, status, message, send_body):
        self.headers_for(status, "text/plain; charset=utf-8", len(message))
        if send_body:
            self.wfile.write(message)

    def headers_for(self, status, content_type, size):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                         "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()

    def log_request(self, code="-", size="-"):
        path = getattr(self, "path", "").partition("?")[0]
        if path == "/healthz":
            return
        allowed = ("/", "/dashboard.html", "/api/v1/status", "/api/v1/offers",
                   "/api/v1/windows", "/api/v1/openapi.json")
        self.log_message('"%s %s" %s %s', self.command, path if path in allowed else "(unknown route)", code, size)


def make_server(address, report_file, config_file):
    server = ThreadingHTTPServer(address, DashboardHandler)
    server.report_file = report_file
    server.snapshots = SnapshotCache(report_file)
    server.started_at = time.time()
    server.config_file = config_file
    return server


def stop_worker(worker):
    if worker.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(worker.pid, signal.SIGTERM)
        else:
            worker.terminate()
    except ProcessLookupError:
        worker.wait()
        return
    try:
        worker.wait(timeout=10)
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            os.killpg(worker.pid, signal.SIGKILL)
        else:
            worker.kill()
        worker.wait()


def main():
    config = Path(os.environ.get("SCANNER_CONFIG", APP_DIR / "settings.json")).expanduser()
    data = Path(os.environ.get("SCANNER_DATA_DIR", APP_DIR / "data")).expanduser()
    port = int(os.environ.get("SCANNER_PORT", "8787"))
    host = os.environ.get("SCANNER_BIND_ADDRESS", "127.0.0.1")
    stop = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_args: stop.set())
    with make_server((host, port), data / "dashboard.html", config) as server:
        worker = subprocess.Popen([sys.executable, str(APP_DIR / "scan.py"), "watch"],
                                  start_new_session=os.name == "posix")
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        print(f"Serving dashboard on {host}:{server.server_port}", flush=True)
        try:
            while worker.poll() is None and not stop.wait(0.25):
                pass
        finally:
            server.shutdown()
            stop_worker(worker)
            thread.join()
    return 0 if stop.is_set() else (worker.returncode or 0)


if __name__ == "__main__":
    sys.exit(main())

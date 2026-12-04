"""Bounded, persistent HTTPS reads from the scanner's public data sources."""

import http.client
import math
from pathlib import Path
from queue import Empty, LifoQueue
import ssl
import subprocess
import tempfile
import time
from urllib.parse import urljoin, urlsplit
from urllib.request import getproxies_environment, proxy_bypass_environment
import zlib


BODY_LIMIT = 12 * 1024 * 1024
IDLE_SECONDS = 90
MAX_PER_ORIGIN = 3
ORIGINS = ("cloud.vast.ai", "app.peryn.ai", "api.kraken.com", "pool.kryptex.com", "big.one",
           "api.gateio.ws", "rvn.2miners.com", "erg.2miners.com", "conflux.herominers.com")
TLS = ssl.create_default_context()
POOLS = {host: LifoQueue(MAX_PER_ORIGIN) for host in ORIGINS}
for pool in POOLS.values():
    for _ in range(MAX_PER_ORIGIN):
        pool.put(None)


def _remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError("Public HTTPS read timed out")
    return seconds


def _parts(url):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.username is not None or parts.password is not None
            or parts.hostname not in POOLS or parts.port not in (443, None)):
        raise ValueError("Expected an HTTPS URL on a configured public data source")
    return parts


def _body(response, headers, connection, deadline):
    declared = headers.get("content-length")
    if declared is not None and (not declared.isdigit() or int(declared) > BODY_LIMIT):
        raise ValueError("Invalid or excessive HTTPS response length")
    encoding = headers.get("content-encoding", "identity").strip().lower()
    if encoding not in ("identity", "gzip"):
        raise ValueError("Unsupported HTTPS response encoding")
    inflater = zlib.decompressobj(16 + zlib.MAX_WBITS) if encoding == "gzip" else None
    data = bytearray()
    wire_bytes = 0
    while True:
        timeout = _remaining(deadline)
        if connection.sock is not None:
            connection.sock.settimeout(timeout)
        chunk = response.read1(64 * 1024)
        if not chunk:
            break
        wire_bytes += len(chunk)
        if wire_bytes > BODY_LIMIT:
            raise ValueError("HTTPS response exceeds wire size limit")
        decoded = inflater.decompress(chunk, BODY_LIMIT + 1 - len(data)) if inflater else chunk
        data.extend(decoded)
        if len(data) > BODY_LIMIT:
            raise ValueError("HTTPS response exceeds decoded size limit")
    if declared is not None and int(declared) != wire_bytes:
        raise ValueError("Incomplete HTTPS response")
    if inflater and (not inflater.eof or inflater.unused_data):
        raise ValueError("Invalid or incomplete gzip response")
    return bytes(data)


def _proxied(url, deadline):
    """Retain system curl's HTTPS proxy support when the environment requests it."""
    with tempfile.TemporaryDirectory() as tmp:
        header_file = Path(tmp) / "headers"
        timeout = _remaining(deadline)
        with subprocess.Popen(
            ["curl", "--disable", "--silent", "--show-error", "--fail",
             "--proto", "=https", "--max-time", str(timeout), "--max-filesize",
             str(BODY_LIMIT), "--header", "Accept-Encoding: identity", "--dump-header",
             str(header_file), "--", url], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ) as process:
            try:
                data = process.stdout.read(BODY_LIMIT + 1)
                if len(data) > BODY_LIMIT:
                    raise ValueError("HTTPS proxy response exceeds size limit")
                code = process.wait(timeout=_remaining(deadline))
            finally:
                if process.poll() is None:
                    process.kill()
            if code:
                raise RuntimeError(f"Public HTTPS proxy request failed (curl {code})")
        status = None
        headers = {}
        for line in header_file.read_text(encoding="latin-1").splitlines():
            if line.startswith("HTTP/"):
                status = int(line.split()[1])
                headers = {}
            elif ":" in line:
                key, value = line.split(":", 1)
                headers[key.lower()] = value.strip()
        if status is None or headers.get("content-encoding", "identity") != "identity":
            raise ValueError("Invalid or unexpectedly encoded HTTPS proxy response")
        return status, headers, data


def _request(url, parts, deadline):
    # Each slot is either empty or owns an idle connection. One caller owns it
    # until the entire response has been consumed or the socket has been closed.
    pool = POOLS[parts.hostname]
    try:
        idle = pool.get(timeout=_remaining(deadline))
    except Empty:
        raise TimeoutError("Timed out waiting for a public HTTPS connection") from None
    connection = None
    reusable = False
    try:
        if idle is not None:
            last_used, connection = idle
            if time.monotonic() - last_used > IDLE_SECONDS:
                connection.close()
                connection = None
        proxies = getproxies_environment()
        if (proxies.get("https") or proxies.get("all")) and not proxy_bypass_environment(parts.hostname, proxies):
            return _proxied(url, deadline)
        target = parts.path or "/"
        if parts.query:
            target += "?" + parts.query
        while True:
            reused = connection is not None
            timeout = _remaining(deadline)
            if not reused:
                connection = http.client.HTTPSConnection(parts.hostname, timeout=timeout, context=TLS)
            connection.timeout = timeout
            if connection.sock is not None:
                connection.sock.settimeout(timeout)
            try:
                connection.request("GET", target, headers={
                    "Accept": "application/json", "Accept-Encoding": "gzip",
                    "User-Agent": "GPU-rental-evaluator/1.0",
                })
                response = connection.getresponse()
                break
            except (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                # A server can close an idle keep-alive between polls. Repeat a
                # read once on a fresh socket, only if the first socket was reused.
                if not reused:
                    raise
                connection.close()
                connection = None
        with response:
            headers = {k.lower(): v.strip() for k, v in response.getheaders()}
            if response.status in (301, 302, 303, 307, 308):
                return response.status, headers, b""
            if not 200 <= response.status < 300:
                raise RuntimeError(f"HTTP {response.status} from {parts.hostname}")
            data = _body(response, headers, connection, deadline)
            reusable = not response.will_close and connection.sock is not None
            return response.status, headers, data
    finally:
        if connection is not None and not reusable:
            connection.close()
        pool.put((time.monotonic(), connection) if reusable else None)


def fetch(url, timeout=12):
    """Read fresh bytes and source headers, with up to three HTTPS redirects."""
    if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("A finite positive timeout is required")
    deadline = time.monotonic() + timeout
    for _ in range(4):
        parts = _parts(url)
        status, headers, data = _request(url, parts, deadline)
        if 200 <= status < 300:
            return data, headers
        if status not in (301, 302, 303, 307, 308) or not headers.get("location"):
            raise RuntimeError(f"Unexpected HTTP status {status} from {parts.hostname}")
        url = urljoin(url, headers["location"])
    raise RuntimeError("Too many HTTPS redirects")

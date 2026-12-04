"""Monitor private rental candidates using public, read-only market sources."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import threading
import time

from economics import COINS, GPUS, MINER_FEES, PROFILES, evaluate_batch, validate_settings
from history import get_summary, record
from markets import BOOK_MAX_AGE, POOL_MAX_AGE, cash_timing, get_market
from rentals import get_offers
from report import write_report


BASE = Path(__file__).resolve().parent
KINDS = ("interruptible", "on-demand")


def collect(interval):
    groups, markets, errors = {}, {}, []
    # Separate pools prevent a busy rental endpoint from delaying coin data.
    with ThreadPoolExecutor(max_workers=min(5, len(COINS))) as market_pool, ThreadPoolExecutor(max_workers=2) as rental_pool:
        jobs = {market_pool.submit(get_market, coin): coin for coin in COINS}
        for gpu in GPUS:
            for kind in KINDS:
                jobs[rental_pool.submit(get_offers, gpu, kind)] = (gpu, kind)
        for future in as_completed(jobs):
            key = jobs[future]
            try:
                result = future.result()
                if isinstance(key, tuple):
                    groups[key] = result
                else:
                    markets[key] = result
            except Exception as exc:
                source = " / ".join(key) if isinstance(key, tuple) else key
                errors.append(f"{source}: {exc}")
    now = time.time()
    for key, group in list(groups.items()):
        age = now - group["observed_at"]
        if not -5 <= age <= min(120, interval * 1.6):
            del groups[key]
            errors.append(f"{' / '.join(key)}: stale rental response")
    for coin, market in list(markets.items()):
        if (not -5 <= now - market["book_time"] <= BOOK_MAX_AGE
                or not -5 <= now - market["pool_time"] <= POOL_MAX_AGE):
            del markets[coin]
            errors.append(f"{coin}: data expired during scan")
    return now, groups, markets, sorted(errors)


def scan(data_dir, config_path):
    settings = validate_settings(json.loads(config_path.read_text()))
    interval = settings["interval"]
    now, groups, markets, errors = collect(interval)
    offers = [offer for group in groups.values() for offer in group["offers"]]
    rows = [row for coin in COINS for row in evaluate_batch(offers, coin, markets.get(coin), settings)]
    for row in rows:
        row["cash_timing"] = cash_timing(row, markets.get(row["coin"]), row["session_hours"])
    # A change of benchmark, cost assumptions or earnings model starts a new window.
    policy = [settings, [[*key, values] for key, values in sorted(PROFILES.items())], MINER_FEES, 5]
    policy_id = hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()
    history = record(data_dir / "history.sqlite3", now, interval, rows, groups, errors, policy_id)
    rows.sort(key=lambda r: (r["state"] == "unknown", -(r["profit_hour"] or 0), r["id"]))
    listings = sum(len(group["offers"]) for group in groups.values())
    coverage = [
        f"{listings} rental quotes across {len(groups)} of {len(GPUS) * len(KINDS)} searches. "
        "Verified single-card Vast.ai offers with at least 95% reported reliability.",
        "Up to 100 low-priced results per GPU and rental type. Vast groups listings; an omitted "
        "offer may still be available. Each bid floor can be outbid.",
        "GPU hashrates are benchmarks. Power or connectivity gaps can prevent an estimate. "
        "A positive result still requires the card to deliver its assumed pool-credited work.",
        "Each row values one session's estimated output against available exchange bids. A fleet shares that "
        "depth. Sales may need batching to meet venue minimums; payout, withdrawal and tax "
        "costs specific to your account are excluded.",
    ]
    for key, group in sorted(groups.items()):
        if "Skipped " in group["note"]:
            coverage.append(f"{key[0]} {key[1]}: {group['note']}")
    latest = dict(history, now=now, interval=interval, status=errors, rows=rows,
                  market_info=markets, coverage=coverage, assumptions=settings)
    write_report(data_dir / "dashboard.html", latest)
    positive = [r for r in rows if r["state"] == "positive"]
    priced = [r for r in rows if r["state"] in ("positive", "negative", "flat")]
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S %Z')} | {listings} rental quotes | "
          f"{len(priced)} priced coin/offer pairs | {len(positive)} positive | "
          f"{len(errors)} source errors", flush=True)
    if priced:
        best = priced[0]
        print(f"Best: {best['coin']} {best['gpu']} {best['kind']} #{best['id']} "
              f"{best['profit_hour']:+.4f} USD/h after modeled costs", flush=True)
    for error in errors:
        print(error, file=sys.stderr, flush=True)
    return interval


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("once", "watch", "status"))
    args = parser.parse_args(argv)
    data = Path(os.environ.get("SCANNER_DATA_DIR", BASE / "data")).expanduser()
    config = Path(os.environ.get("SCANNER_CONFIG", BASE / "settings.json")).expanduser()
    if args.command == "status":
        print(json.dumps(get_summary(data / "history.sqlite3"), indent=2))
        return 0
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    with (data / "scanner.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("A scanner is already running in this data directory.", file=sys.stderr)
            return 1
        while not stop.is_set():
            start = time.monotonic()
            interval = scan(data, config)
            if args.command == "once":
                break
            stop.wait(max(1, start + interval - time.monotonic()))
    return 0


if __name__ == "__main__":
    sys.exit(main())

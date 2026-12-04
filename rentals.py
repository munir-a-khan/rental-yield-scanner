"""Look up current Vast.ai offers for the renter's own procurement decisions."""

import json
import math
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode

from netread import fetch


SEARCH_URL = "https://cloud.vast.ai/api/v0/bundles/"
SEARCH_LIMIT = 100
DISK_GB = 8
MIN_RELIABILITY = 0.95
TYPES = {"on-demand": "on-demand", "interruptible": "bid"}
# The API reports usable VRAM in MiB, a little below the nominal GB figure.
MIN_DESKTOP_VRAM = {"RTX 4090": 23 * 1024, "RTX 5080": 15 * 1024, "RTX 5090": 31 * 1024}


def _number(row, key):
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < 0:
        return None
    return float(value)


def _max_hours(row, observed):
    duration = _number(row, "duration")
    end_date = _number(row, "end_date")
    bounds = []
    if duration is not None:
        bounds.append(duration)
    if end_date is not None:
        bounds.append(max(0, end_date - observed))
    return min(bounds) / 3600 if bounds else None


def _read_offer(row, gpu, kind, observed):
    if not isinstance(row, dict):
        raise ValueError("invalid offer row")
    if (row.get("gpu_name") != gpu or row.get("num_gpus") != 1
            or row.get("verification") != "verified" or row.get("rentable") is not True
            or row.get("rented") is not False):
        return None
    reliability = _number(row, "reliability")
    if reliability is None or reliability > 1:
        raise ValueError("missing or invalid reliability")
    if reliability < MIN_RELIABILITY:
        return None
    vram = _number(row, "gpu_ram")
    minimum_vram = MIN_DESKTOP_VRAM.get(gpu)
    if minimum_vram and (vram is None or vram < minimum_vram):
        return None

    offer_id = row.get("id")
    if isinstance(offer_id, bool) or not isinstance(offer_id, (str, int)) or not str(offer_id).isdigit():
        raise ValueError("invalid offer ID")
    price = _number(row, "dph_total")
    up_gb = _number(row, "inet_up_cost")
    down_gb = _number(row, "inet_down_cost")
    if price is None or price == 0 or up_gb is None or down_gb is None:
        raise ValueError("missing or invalid total or transfer tariff")
    min_bid = _number(row, "min_bid") if kind == "interruptible" else None
    if kind == "interruptible" and (min_bid is None or price + 1e-8 < min_bid):
        raise ValueError("missing minimum bid or rental total below minimum bid")
    power = _number(row, "gpu_max_power") or None
    up_mbps = _number(row, "inet_up")
    down_mbps = _number(row, "inet_down")
    flags = []
    if power is None:
        flags.append("GPU power limit unavailable")
    if not up_mbps or not down_mbps:
        flags.append("Network speed missing or reported as zero")
    if not _number(row, "cpu_cores_effective"):
        flags.append("Effective CPU allocation missing or reported as zero")
    return {
        "id": str(offer_id), "provider": "Vast.ai", "gpu": gpu, "kind": kind,
        "rental_observed_at": observed,
        "price_hour": price, "up_gb": up_gb, "down_gb": down_gb,
        "reliable": reliability, "power_w": power, "gpu_ram_mb": vram,
        "up_mbps": up_mbps, "down_mbps": down_mbps, "storage_gb": DISK_GB,
        "disk_hour": _number(row, "storage_total_cost"),
        "min_bid": min_bid, "max_hours": _max_hours(row, observed),
        "location": row.get("geolocation") or "Unknown", "flags": flags,
        "url": f"https://cloud.vast.ai/create/?id={offer_id}",
    }


def get_offers(gpu, kind):
    """One read of the lowest-priced verified single-card offers for an exact model.

    Vast may rotate representatives of equivalent offers. Presence is meaningful.
    An offer absent from a nonempty grouped search has unknown status.
    """
    if not isinstance(gpu, str) or not gpu.strip() or "laptop" in gpu.lower():
        raise ValueError("Use an exact desktop or datacenter GPU model name")
    if kind not in TYPES:
        raise ValueError("kind must be on-demand or interruptible")
    query = {
        "gpu_name": {"eq": gpu}, "num_gpus": {"eq": 1},
        "verified": {"eq": True}, "rentable": {"eq": True}, "rented": {"eq": False},
        "reliability": {"gte": MIN_RELIABILITY}, "type": TYPES[kind],
        "allocated_storage": DISK_GB, "order": [["dph_total", "asc"]], "limit": SEARCH_LIMIT,
    }
    url = SEARCH_URL + "?" + urlencode({"q": json.dumps(query, separators=(",", ":"))})
    body, headers = fetch(url)
    data = json.loads(body)
    if not isinstance(data, dict) or not isinstance(data.get("offers"), list):
        raise ValueError("Vast returned no valid offer list")
    # A locally fresh read can be a prior response served by a CDN. Never
    # manufacture an observation timestamp when source freshness is unknown.
    try:
        observed = parsedate_to_datetime(headers["date"]).timestamp()
        age = int(headers.get("age", 0))
        if age < 0:
            raise ValueError("negative HTTP cache age")
        observed -= age
        if headers.get("last-modified"):
            observed = min(observed, parsedate_to_datetime(headers["last-modified"]).timestamp())
    except (KeyError, TypeError, ValueError, OverflowError, OSError) as error:
        raise ValueError("Vast returned no valid source timestamp") from error
    raw = data["offers"]
    notes = []
    capped = data.get("truncated") is not False or len(raw) >= SEARCH_LIMIT
    if capped:
        notes.append("Search limit or provider truncation may hide eligible offers.")
    if raw:
        notes.append("Search results are grouped. Missing offer IDs have unknown status.")
    offers = {}
    invalid = 0
    for row in raw:
        try:
            offer = _read_offer(row, gpu, kind, observed)
        except ValueError:
            invalid += 1
            continue
        if offer:
            offers[offer["id"]] = offer
    if invalid:
        notes.append(f"Skipped {invalid} records with invalid identity, reliability or pricing.")
    notes.append(f"USD/hour includes {DISK_GB} GB disk. Transfers are priced per GB.")
    if kind == "interruptible":
        notes.append("Interruptible prices are minimum bid quotes. Winning bids may cost more.")
    return {
        "offers": list(offers.values()), "complete": not raw and not capped,
        "observed_at": observed, "source": SEARCH_URL, "note": " ".join(notes),
    }

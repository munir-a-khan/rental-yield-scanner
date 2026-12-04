"""Price a single hypothetical rental against a single coin's bid book."""

import math
from typing import NamedTuple


class Profile(NamedTuple):
    watts: int
    rate: float
    source: str
    note: str


PEARL_BENCH = "https://redpearlminer.com/pearl-hashrate"
GPU_BENCH = "https://pool.kryptex.com/en/device/gpu/nvidia/nvidia-geforce-rtx-"
GPUS = ("RTX 4090", "RTX 5080", "RTX 5090")
COINS = ("PRL", "QTC")
# Use the first profile whose power requirement the host can meet. Rates for
# PRL already account for miner fees. Lower-power tuned profiles use a discount.
PROFILES = {
    ("PRL", "RTX 4090"): [
        Profile(449, 288.9, PEARL_BENCH, "Measured SRBMiner median, miner fee included."),
        Profile(320, 280, "https://hashrate.no/gpus/4090/PRL",
                "Planning rate of 280 TH/s against a tuned 333.6 TH/s result at a 320 W limit."),
    ],
    ("PRL", "RTX 5080"): [
        Profile(360, 234, PEARL_BENCH, "Stock redPeaRL median, miner fee included."),
        Profile(250, 180, "https://hashrate.no/gpus/5080/PRL",
                "Planning rate of 180 TH/s against a tuned 202 TH/s result at a 250 W limit."),
    ],
    ("PRL", "RTX 5090"): [
        Profile(575, 408, PEARL_BENCH, "Stock redPeaRL median, miner fee included."),
        Profile(450, 390 * .98, "https://prl.suprnova.cc/stratum-spec.html",
                "Pool-tested 390 TH/s at 450 W, less a 2% miner fee."),
    ],
    ("QTC", "RTX 4090"): [Profile(380, 1.48, GPU_BENCH + "4090", "Kryptex GPU estimate at 380 W.")],
    ("QTC", "RTX 5080"): [Profile(245, 1.04, GPU_BENCH + "5080", "Kryptex GPU estimate at 245 W.")],
    ("QTC", "RTX 5090"): [Profile(525, 1.81, GPU_BENCH + "5090", "Kryptex GPU estimate at 525 W.")],
}


def bid_proceeds(bids, quantity):
    """Fill one modeled sale, consuming bids from best to worst."""
    remaining = quantity
    proceeds = 0.0
    for price, size in bids:
        take = min(remaining, size)
        proceeds += take * price
        remaining -= take
        if remaining <= quantity * 1e-12:
            return proceeds
    return None


def evaluate(offer, coin, market, assumptions):
    row = dict(offer, coin=coin, state="unknown", reason="", hashrate=None,
               unit="TH/s" if coin == "PRL" else "GH/s", total_hour=None,
               profit_hour=None, daily_profit=None, revenue_hour=None,
               coins_day=None, cost_coin=None, sale_coin=None, payback_minutes=None,
               since=None, seconds=0, samples=0)
    transfer = (row["down_gb"] * assumptions["download_gb"]
                + row["up_gb"] * assumptions["upload_gb"])
    hours = assumptions["average_hours"]
    if offer.get("max_hours") is not None:
        hours = min(hours, offer["max_hours"])
    row["session_hours"] = hours
    if hours <= 0:
        row["reason"] = "Advertised contract has expired"
        return row
    row["total_hour"] = row["price_hour"] + transfer / hours
    if offer.get("flags"):
        row["reason"] = "; ".join(offer["flags"])
        return row
    profiles = PROFILES[(coin, offer["gpu"])]
    power = offer.get("power_w") or 0
    profile = next((p for p in profiles if power >= p.watts), None)
    if not profile:
        row["reason"] = f"Power ceiling below the {profiles[-1].watts} W benchmark or unavailable"
        return row
    row.update(hashrate=profile.rate, benchmark_url=profile.source, profile_note=profile.note)
    if market is None:
        row["reason"] = "Fresh pool rate and sell bids unavailable"
        return row
    miner_factor = 1.0 - assumptions["qtc_miner_fee"] if coin == "QTC" else 1.0
    quantity = (profile.rate * market["coins_per_unit_day"]
                * assumptions["productive"] * miner_factor)
    row["coins_day"] = quantity
    row["cost_coin"] = row["total_hour"] * 24 / quantity
    session_quantity = quantity * hours / 24
    proceeds = bid_proceeds(market["bids"], session_quantity)
    if proceeds is None:
        row["reason"] = "Insufficient visible bids to sell this rental's estimated output"
        return row
    revenue = proceeds * (1.0 - assumptions["sell_fee"]) / hours
    profit = revenue - row["total_hour"]
    row.update(revenue_hour=revenue, profit_hour=profit, daily_profit=profit * 24,
               sale_coin=revenue * 24 / quantity)
    row["state"] = "flat" if abs(profit) < 1e-9 else ("positive" if profit > 0 else "negative")
    spread = revenue - row["price_hour"]
    if spread > 0:
        row["payback_minutes"] = 60 * transfer / spread
    return row


def validate_settings(data):
    limits = {
        "interval": (30, 3600), "productive": (0.001, 1), "sell_fee": (0, 0.99),
        "qtc_miner_fee": (0, 0.99), "download_gb": (0, 10000), "upload_gb": (0, 10000),
        "average_hours": (0.01, 8760),
    }
    if set(data) != set(limits):
        raise ValueError("The scanner settings must match the keys in settings.json")
    for key, (low, high) in limits.items():
        val = data[key]
        if (type(val) not in (int, float) or not math.isfinite(val)
                or not low <= val <= high):
            raise ValueError(f"Invalid {key} (expected {low} to {high})")
    return data

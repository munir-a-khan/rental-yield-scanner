"""Price a single hypothetical rental against a single coin's bid book."""

import math
from typing import NamedTuple

from native_quote import INSUFFICIENT_DEPTH, OK, bid_proceeds, quote_batch


class Profile(NamedTuple):
    watts: int
    rate: float
    source: str
    note: str


PEARL_BENCH = "https://redpearlminer.com/pearl-hashrate"
GPU_BENCH = "https://pool.kryptex.com/en/device/gpu/nvidia/nvidia-geforce-rtx-"
GPUS = ("RTX 4090", "RTX 5080", "RTX 5090")
HASH_UNITS = {"PRL": "TH/s", "QTC": "GH/s", "RVN": "MH/s", "ERG": "MH/s", "CFX": "MH/s"}
COINS = tuple(HASH_UNITS)
# Rigel publishes algorithm-specific dev fees. PRL rates already include the fee.
MINER_FEES = {"RVN": .01, "ERG": .01, "CFX": .02}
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
# Kryptex's single-card figures are gross. Power is the published benchmark
# draw and hosts below it cannot be priced using that benchmark.
for coin, algorithm, benchmarks in (
    ("RVN", "KawPow", [(330, 65), (250, 56.08), (460, 100.5)]),
    ("ERG", "Autolykos2", [(240, 265), (175, 315), (295, 575)]),
    ("CFX", "Octopus", [(280, 116.66), (235, 111.65), (485, 210)]),
):
    for model, (watts, rate) in zip(("4090", "5080", "5090"), benchmarks):
        PROFILES[(coin, "RTX " + model)] = [
            Profile(watts, rate, GPU_BENCH + model,
                    f"Kryptex {algorithm} benchmark at {watts} W. Rigel developer fee {MINER_FEES[coin]:.0%}.")
        ]



def evaluate(offer, coin, market, assumptions):
    """Compatibility entry point for one hypothetical rental."""
    return evaluate_batch([offer], coin, market, assumptions)[0]


def evaluate_batch(offers, coin, market, assumptions, *, backend="auto"):
    """Evaluate each offer independently against one coin's full order book."""
    rows, prepared, inputs = [], [], []
    unit = HASH_UNITS[coin]
    for offer in offers:
        row = dict(offer, coin=coin, state="unknown", reason="", hashrate=None,
                   unit=unit, total_hour=None, profit_hour=None, daily_profit=None,
                   revenue_hour=None, coins_day=None, cost_coin=None, sale_coin=None,
                   payback_minutes=None, since=None, seconds=0, samples=0)
        rows.append(row)
        transfer = (row["down_gb"] * assumptions["download_gb"]
                    + row["up_gb"] * assumptions["upload_gb"])
        hours = assumptions["average_hours"]
        if offer.get("max_hours") is not None:
            hours = min(hours, offer["max_hours"])
        row["session_hours"] = hours
        if hours <= 0:
            row["reason"] = "Advertised contract has expired"
            continue
        total_hour = row["price_hour"] + transfer / hours
        if not math.isfinite(total_hour):
            row["reason"] = "Invalid or out-of-range rental cost"
            continue
        row["total_hour"] = total_hour
        if offer.get("flags"):
            row["reason"] = "; ".join(offer["flags"])
            continue
        profiles = PROFILES.get((coin, offer["gpu"]), ())
        if not profiles:
            row["reason"] = "No verified GPU benchmark for this coin"
            continue
        power = offer.get("power_w") or 0
        profile = next((p for p in profiles if power >= p.watts), None)
        if not profile:
            row["reason"] = f"Power ceiling below the {profiles[-1].watts} W benchmark or unavailable"
            continue
        row.update(hashrate=profile.rate, benchmark_url=profile.source, profile_note=profile.note)
        if market is None or market.get("coin", coin) != coin:
            row["reason"] = "Fresh pool rate and sell bids unavailable"
            continue
        prepared.append(row)
        inputs.append((profile.rate, row["price_hour"], transfer, hours))

    if inputs:
        miner_fee = assumptions["qtc_miner_fee"] if coin == "QTC" else MINER_FEES.get(coin, 0)
        quotes = quote_batch(inputs, market["bids"], unit=unit, pool_rate=market["coins_per_unit_day"],
                             productive=assumptions["productive"], miner_fee=miner_fee,
                             sale_fee=assumptions["sell_fee"], backend=backend)
        for row, q in zip(prepared, quotes):
            if q.status not in (OK, INSUFFICIENT_DEPTH):
                row["reason"] = "Invalid or out-of-range market, order book or rental inputs"
                continue
            row.update(total_hour=q.total_hour, coins_day=q.coins_day, cost_coin=q.cost_coin)
            if q.status == INSUFFICIENT_DEPTH:
                row["reason"] = "Insufficient visible bids to sell this rental's estimated output"
                continue
            row.update(revenue_hour=q.revenue_hour, profit_hour=q.profit_hour, daily_profit=q.daily_profit,
                       sale_coin=q.sale_coin, payback_minutes=q.payback_minutes)
            row["state"] = "flat" if abs(q.profit_hour) < 1e-9 else ("positive" if q.profit_hour > 0 else "negative")
    return rows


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

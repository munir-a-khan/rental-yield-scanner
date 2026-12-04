"""Read public mining-pool estimates and executable sell-side order books."""

import json
import math
import time
from datetime import datetime
from email.utils import parsedate_to_datetime
from functools import lru_cache

from economics import bid_proceeds
from netread import fetch


PERYN = "https://app.peryn.ai/api/v1/pool"
KRAKEN = "https://api.kraken.com/0/public/Depth?pair=PEARLUSD&count=50"
KRAKEN_PAIR = "https://api.kraken.com/0/public/AssetPairs?pair=PEARLUSD"
KRYPTEX_REVENUE = "https://pool.kryptex.com/api/v1/daily-revenue/qtc?hashrate=1000000000"
KRYPTEX_BLOCKS = "https://pool.kryptex.com/qtc/api/v1/pool/blocks"
KRYPTEX_INFO = "https://pool.kryptex.com/qtc/api/v1/pool/info"
BIGONE = "https://big.one/api/v3/asset_pairs/QTC-USDT"
BIGONE_DEPTH = BIGONE + "/depth?limit=50"
BIGONE_TRADES = BIGONE + "/trades?limit=5"
BIGONE_PAIRS = "https://big.one/api/v3/asset_pairs"
GATE_SPOT = "https://api.gateio.ws/api/v4/spot"
KRYPTEX = "https://pool.kryptex.com"
# Kryptex pool identity, algorithm and a separately operated chain-tip witness.
PPS_MARKETS = {
    "RVN": ("Ravencoin", "KawPow", "https://rvn.2miners.com/api/stats"),
    "ERG": ("Ergo", "Autolykos", "https://erg.2miners.com/api/stats"),
    "CFX": ("Conflux", "Octopus", "https://conflux.herominers.com/api/stats"),
}

# Pool estimates may be cached for a minute. Orders require a newer observation.
POOL_MAX_AGE = 300
BOOK_MAX_AGE = 120


def _number(value, label):
    if isinstance(value, bool):
        raise ValueError(f"Invalid {label}: {value}")
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValueError(f"Invalid {label}: {value}")
    return result


def _fresh(timestamp, max_age, label):
    stamp = _number(timestamp, label)
    age = time.time() - stamp
    if age < -15 or age > max_age:
        raise ValueError(f"{label} is outside its freshness window (age {age:.0f}s)")
    return stamp


def _iso_time(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Source timestamp has no time zone")
    return stamp.timestamp()


def _read(url, max_age):
    try:
        body, headers = fetch(url, timeout=12)
    except (OSError, RuntimeError) as error:
        raise ValueError(f"Could not read {url}: {error}") from error
    date = parsedate_to_datetime(headers["date"]).timestamp()
    # Some CDNs rewrite Date on cache hits. Subtracting Age is conservative.
    age = int(headers.get("age", 0))
    if age < 0:
        raise ValueError(f"Invalid HTTP cache age from {url}")
    observed = date - age
    if headers.get("last-modified"):
        observed = min(observed, parsedate_to_datetime(headers["last-modified"]).timestamp())
    return json.loads(body), _fresh(observed, max_age, url)


def _validate_book(bids, asks):
    bids = [[_number(price, "bid price"), _number(size, "bid size")] for price, size in bids]
    asks = [_number(price, "ask price") for price in asks]
    if not bids or not asks or bids[0][0] >= min(asks):
        raise ValueError("Order book is empty or crossed")
    if any(left[0] <= right[0] for left, right in zip(bids, bids[1:])):
        raise ValueError("Bid levels must have distinct prices in descending order")
    return bids


def _optional_number(value):
    try:
        return _number(value, "settlement rule")
    except (TypeError, ValueError, OverflowError):
        return None


class UntradeablePair(ValueError):
    """The venue positively identified a different asset or a non-trading pair."""


@lru_cache(maxsize=4)
def _order_rules(coin, hour):
    """Refresh relatively static public pair rules once per UTC clock hour."""
    if coin == "PRL":
        data, observed = _read(KRAKEN_PAIR, 86400)
        if data["error"]:
            if any("unknown asset pair" in str(error).lower() for error in data["error"]):
                raise UntradeablePair("Kraken does not list PEARL/USD")
            raise ValueError("Kraken order metadata unavailable")
        pair = data["result"]["PEARLUSD"]
        if pair["wsname"] != "PEARL/USD":
            raise UntradeablePair("Unexpected Kraken market identity")
        if pair["status"] != "online":
            raise UntradeablePair(f"Kraken PEARL/USD trading status is {pair['status']}")
        minimum_coin = _number(pair["ordermin"], "minimum base quantity")
        minimum_quote = _number(pair["costmin"], "minimum order value")
        digits = pair["lot_decimals"]
    else:
        data, observed = _read(BIGONE_PAIRS, 86400)
        if data["code"] != 0:
            raise ValueError("BigONE asset pairs unavailable")
        pair = next(r for r in data["data"] if r["name"] == "QTC-USDT")
        if pair["base_asset"]["name"] != "Quantus" or pair["quote_asset"]["symbol"] != "USDT":
            raise UntradeablePair("Unexpected BigONE QTC-USDT asset identity")
        minimum_coin = None  # BigONE publishes quote value and base precision.
        minimum_quote = _number(pair["min_quote_value"], "minimum order value")
        digits = pair["base_scale"]
    if type(digits) is not int or not 0 <= digits <= 16:
        raise ValueError("Invalid order quantity precision")
    return {"order_min_coins": minimum_coin, "order_min_quote": minimum_quote,
            "quantity_decimals": digits, "exchange_rules_at": observed}


def _settlement(coin, info):
    if coin == "PRL":
        payouts = info.get("payouts") or {}
        floor = _optional_number(payouts.get("minimumPrl"))
        rules = {
            "payout_min": floor, "payout_default": floor,
            "cadence": payouts.get("schedule"), "maturity_blocks": _optional_number(payouts.get("coinbaseMaturityBlocks")),
            "maturity_note": "Coinbase maturity applies to block rewards. PPS+ credits accrue separately and can be held.",
            "pool_rules_source": "https://app.peryn.ai/terms?lang=en", "exchange_rules_source": KRAKEN_PAIR,
            "quote_currency": "USD",
        }
    else:
        rules = {
            "payout_min": _optional_number(info.get("minpay")), "payout_default": _optional_number(info.get("defpay")),
            "cadence": "hourly after the wallet threshold", "maturity_blocks": _optional_number(info.get("blocks_for_maturation")),
            "block_seconds": _optional_number(info.get("block_time")),
            "maturity_note": "PROP reward timing also depends on pool luck.",
            "pool_rules_source": "https://pool.kryptex.com/en/articles/how-to-mine-quantus-en",
            "exchange_rules_source": BIGONE_PAIRS, "quote_currency": "USDT",
        }
    try:
        rules.update(_order_rules(coin, int(time.time() // 3600)))
    except UntradeablePair:
        raise
    except (KeyError, StopIteration, TypeError, ValueError, OSError, RuntimeError, OverflowError):
        # Estimated accrual can still be observed when optional order rules are unavailable.
        pass
    return rules


def cash_timing(row, market, rental_hours):
    """Compare one session's accrued quantity with the public rules, from zero balances."""
    daily = row.get("coins_day")
    if not market or not daily:
        return "Session output unknown"
    rules = market.get("settlement") or {}
    quantity = daily * rental_hours / 24
    prefix = f"{quantity:.4g} {row['coin']} in {rental_hours:g} h"
    limits = []
    payout = rules.get("payout_default")
    if payout and quantity < payout:
        limits.append("below pool payout")
    if rules.get("quantity_decimals") is not None:
        scale = 10 ** rules["quantity_decimals"]
        tradable = math.floor(quantity * scale) / scale
        minimum = rules.get("order_min_coins")
        value = bid_proceeds(market["bids"], tradable)
        if (minimum and tradable < minimum) or (value is not None and value < rules["order_min_quote"]):
            limits.append("below order minimum")
        elif value is None:
            limits.append("session bid depth insufficient")
    else:
        limits.append("order rules unknown")
    if not payout:
        limits.append("pool threshold unknown")
    return prefix + " · " + (", ".join(limits) if limits else "size clears minima, payout timing varies")


def _pearl():
    pool, pool_http = _read(PERYN, POOL_MAX_AGE)
    if (pool["network"] != "mainnet" or pool["coin"] not in ("PEARL", "PRL")
            or pool["algorithm"] != "pearlhash"):
        raise ValueError("Unexpected Pearl pool network or coin")
    scheme = pool["fees"]["fpps"]
    if scheme["open"] is not True or pool["unit"] != "MAC/s":
        raise ValueError("Peryn PPS+ unavailable or unit changed")
    rate = _number(scheme["prlPerPhDay"], "Peryn PPS+ rate") / 1000  # 1 PH/s = 1000 TH/s
    pool_time = min(pool_http, _fresh(_iso_time(pool["updatedAt"]), POOL_MAX_AGE, "Peryn payout"))

    book, book_http = _read(KRAKEN, BOOK_MAX_AGE)
    if book["error"]:
        raise ValueError(f"Kraken reported {book['error']}")
    levels = book["result"]["PEARLUSD"]
    bids = _validate_book([(r[0], r[1]) for r in levels["bids"]], [r[0] for r in levels["asks"]])
    # Long-resting orders remain executable. Check that the near market is updating.
    near_market = levels["bids"][:5] + levels["asks"][:5]
    latest = max(_number(level[2], "Kraken level timestamp") for level in near_market)
    book_time = min(book_http, _fresh(latest, BOOK_MAX_AGE, "Kraken PEARL/USD depth"))
    return {
        "coin": "PRL", "coins_per_unit_day": rate, "bids": bids,
        "pool_time": pool_time, "book_time": book_time,
        "pool_source": PERYN, "book_source": KRAKEN,
        "settlement": _settlement("PRL", pool),
        "payout_note": "PEARL per TH/s/day. Peryn PPS+ already includes its pool fee and network buffer. Kraken quotes USD.",
    }


def _quantus():
    estimate, pool_time = _read(KRYPTEX_REVENUE, POOL_MAX_AGE)
    info, fee_time = _read(KRYPTEX_INFO, POOL_MAX_AGE)
    if info["ticker"] != "qtc" or "prop" not in info["modes"]:
        raise ValueError("Kryptex QTC PROP unavailable")
    fee = float(info["commission"]["PROP"])
    if not 0 <= fee < 1:
        raise ValueError("Invalid Kryptex PROP fee")
    blocks, _ = _read(KRYPTEX_BLOCKS, POOL_MAX_AGE)
    # Kryptex's calculator returns a scalar with no calculation timestamp.
    # A recent block from this same pool corroborates its continued operation.
    newest = max(_number(row["date"], "QTC block timestamp") for row in blocks["results"])
    pool_time = min(pool_time, fee_time, _fresh(newest, POOL_MAX_AGE, "Kryptex QTC block"))
    # The calculator does not identify fee treatment. Reserve the published
    # PROP fee explicitly when estimating spendable coins.
    rate = _number(estimate, "Kryptex QTC/GH/s/day") * (1 - fee)

    book, book_http = _read(BIGONE_DEPTH, BOOK_MAX_AGE)
    if book["code"] != 0 or book["data"]["asset_pair_name"] != "QTC-USDT":
        raise ValueError("BigONE did not return a QTC/USDT order book")
    levels = book["data"]
    bids = _validate_book([(r["price"], r["quantity"]) for r in levels["bids"]],
                          [r["price"] for r in levels["asks"]])
    # BigONE's depth has no event timestamp. Check its trade feed as a
    # market-liveness witness and carry the older observation downstream.
    trades, trade_http = _read(BIGONE_TRADES, BOOK_MAX_AGE)
    if trades["code"] != 0 or not trades["data"]:
        raise ValueError("BigONE did not return recent QTC/USDT trades")
    latest = max(_iso_time(t["created_at"]) for t in trades["data"])
    book_time = min(book_http, trade_http, _fresh(latest, BOOK_MAX_AGE, "BigONE QTC/USDT trade"))
    return {
        "coin": "QTC", "coins_per_unit_day": rate, "bids": bids,
        "pool_time": pool_time, "book_time": book_time,
        "pool_source": KRYPTEX_REVENUE, "book_source": BIGONE_DEPTH,
        "settlement": _settlement("QTC", info),
        "payout_note": f"QTC per GH/s/day. Kryptex PROP calculator with a conservative {fee:.2%} pool-fee reserve. "
                       "PROP varies with pool luck. BigONE quotes USDT, valued at USD parity.",
    }


def _gate_book(coin, name):
    pair_id = f"{coin}_USDT"
    pair_url = f"{GATE_SPOT}/currency_pairs/{pair_id}"
    pair, _ = _read(pair_url, 3600)
    if ((pair["id"], pair["base"], pair["base_name"], pair["quote"]) != (pair_id, coin, name, "USDT")
            or pair["trade_status"] not in ("tradable", "sellable") or pair["type"] != "normal"):
        raise UntradeablePair(f"Gate {pair_id} identity or sell status could not be verified")
    depth_url = f"{GATE_SPOT}/order_book?currency_pair={pair_id}&limit=50&with_id=true"
    book, http_time = _read(depth_url, BOOK_MAX_AGE)
    bids = _validate_book(book["bids"], [level[0] for level in book["asks"]])
    book_time = min(http_time, _fresh(book["current"] / 1000, BOOK_MAX_AGE, "Gate snapshot"),
                    _fresh(book["update"] / 1000, BOOK_MAX_AGE, "Gate last book change"))
    digits = pair["amount_precision"]
    if type(digits) is not int or not 0 <= digits <= 16:
        raise ValueError("Invalid Gate amount precision")
    rules = {"order_min_coins": _optional_number(pair.get("min_base_amount")),
             "order_min_quote": _number(pair["min_quote_amount"], "Gate minimum quote value"),
             "quantity_decimals": digits, "exchange_rules_source": pair_url,
             "quote_currency": "USDT"}
    return bids, book_time, depth_url, rules


def _kryptex_pps(coin):
    name, algorithm, witness_url = PPS_MARKETS[coin]
    slug = coin.lower()
    revenue_url = f"{KRYPTEX}/api/v1/daily-revenue/{slug}?hashrate=1000000"
    info_url = f"{KRYPTEX}/{slug}/api/v1/pool/info"
    estimate, rate_time = _read(revenue_url, POOL_MAX_AGE)
    info, info_time = _read(info_url, POOL_MAX_AGE)
    if ((info["ticker"], info["name"], info["algo"], info["fee_type"]) != (slug, name, algorithm, "PPS+")
            or "pps" not in info["modes"] or info["directMining"] is not True):
        raise ValueError("Unexpected Kryptex mining asset, algorithm or payout scheme")
    _number(info["valid"], "recent valid pool shares")
    _number(info["workers"], "active pool workers")
    _number(info["hashrate"], "active pool hashrate")
    fee = float(info["commission"]["PPS+"])
    if not 0 <= fee < 1:
        raise ValueError("Invalid Kryptex PPS+ pool fee")
    rate = _number(estimate, f"Kryptex {coin}/MH/s/day") * (1 - fee)

    # The calculator has no embedded clock. Verify the pool's reported chain
    # height against an independent, recently updated node for the same chain.
    witness, witness_http = _read(witness_url, POOL_MAX_AGE)
    if coin == "CFX":
        if witness["config"]["coin"].lower() != "conflux":
            raise ValueError("Unexpected HeroMiners chain")
        node = witness["lastblock"]
        tip_time = _fresh(node["timestamp"], POOL_MAX_AGE, "HeroMiners CFX block")
    else:
        node = next((n for n in witness["nodes"] if n["name"] == f"{slug}_pplns"), None)
        if not node:
            raise ValueError(f"2Miners {coin} node missing")
        tip_time = _fresh(node["lastBeat"], POOL_MAX_AGE, "2Miners node heartbeat")
    block_time = _number(info["block_time"], "target block interval")
    height_difference = abs(_number(node["height"], "reference block height")
                            - _number(info["height"], "Kryptex block height"))
    if height_difference > max(3, math.ceil(POOL_MAX_AGE / block_time)):
        raise ValueError(f"Kryptex {coin} chain height differs from independent node by {height_difference:g}")
    bids, book_time, book_url, rules = _gate_book(coin, name)
    rules.update(payout_min=_optional_number(info.get("minpay")), payout_default=_optional_number(info.get("defpay")),
                 block_seconds=block_time, maturity_blocks=_optional_number(info.get("blocks_for_maturation")),
                 cadence="hourly after the wallet threshold", pool_rules_source=f"{KRYPTEX}/en/{slug}")
    return {
        "coin": coin, "coins_per_unit_day": rate, "bids": bids,
        "pool_time": min(rate_time, info_time, witness_http, tip_time), "book_time": book_time,
        "pool_source": revenue_url, "book_source": book_url, "witness_source": witness_url, "settlement": rules,
        "payout_note": f"{coin} per MH/s/day. Kryptex PPS+ calculator with a conservative {fee:.2%} "
                       "pool-fee reserve. Gate quotes USDT, valued at USD parity.",
    }


def get_market(coin):
    """Return one complete, fresh estimate or raise an error with its source."""
    if coin not in ("PRL", "QTC") and coin not in PPS_MARKETS:
        raise ValueError(f"Unsupported coin: {coin}")
    try:
        if coin == "PRL":
            market = _pearl()
        elif coin == "QTC":
            market = _quantus()
        else:
            market = _kryptex_pps(coin)
        _fresh(market["pool_time"], POOL_MAX_AGE, f"{coin} payout")
        _fresh(market["book_time"], BOOK_MAX_AGE, f"{coin} depth")
        return market
    except (KeyError, IndexError, TypeError, ValueError, OSError, OverflowError) as error:
        raise ValueError(f"{coin} market data unavailable: {error}") from error

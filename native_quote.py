"""Batch session economics with an optional ABI-v1 C library (standard-library ctypes)."""

from __future__ import annotations

import ctypes as ct
from functools import lru_cache
import math
import os
from pathlib import Path
import sys
import struct
from typing import NamedTuple


OK, INVALID_ARGUMENT, INVALID_MARKET, INVALID_BOOK, INVALID_OFFER, NUMERIC_RANGE, INSUFFICIENT_DEPTH = range(7)
UNITS = {unit: i for i, unit in enumerate(("H/s", "kH/s", "MH/s", "GH/s", "TH/s", "PH/s"))}


class Result(NamedTuple):
    status: int
    total_hour: float = 0.
    coins_day: float = 0.
    cost_coin: float = 0.
    revenue_hour: float = 0.
    profit_hour: float = 0.
    daily_profit: float = 0.
    sale_coin: float = 0.
    payback_minutes: float | None = None


class _Market(ct.Structure):
    _fields_ = [(k, ct.c_double) for k in ("rate", "productive", "miner_fee", "sale_fee")] + [("unit", ct.c_int32)]


class _Bid(ct.Structure):
    _fields_ = [("price", ct.c_double), ("quantity", ct.c_double)]


class _Offer(ct.Structure):
    _fields_ = [(k, ct.c_double) for k in ("rate", "rental", "transfer", "hours")] + [("unit", ct.c_int32)]


class _Result(ct.Structure):
    _fields_ = [("status", ct.c_int32), ("has_payback", ct.c_int32)] + [
        (k, ct.c_double) for k in Result._fields[1:]
    ]


# Native ABI packing avoids constructing an intermediate ctypes instance per offer.
# The terminal 0d keeps the C array element's trailing alignment padding.
_OFFER_FORMAT = struct.Struct("@ddddi0d")
_RESULT_FORMAT = struct.Struct("@ii8d")


def _pack_offers(rows, unit):
    array_type = _Offer * len(rows)
    if _OFFER_FORMAT.size != ct.sizeof(_Offer):
        return array_type(*[(*r, unit) for r in rows])
    stride = _OFFER_FORMAT.size
    data = bytearray(len(rows) * stride)
    for i, (rate, rent, transfer, hours) in enumerate(rows):
        _OFFER_FORMAT.pack_into(data, i * stride, rate, rent, transfer, hours, unit)
    return array_type.from_buffer(data)


@lru_cache(maxsize=4)
def _load(explicit):
    if explicit:
        path = Path(explicit)
        if not path.is_absolute():
            raise RuntimeError("RYS_QUOTE_LIBRARY must be an absolute shared library path")
    else:
        name = {"darwin": "librysquote.dylib", "win32": "rysquote.dll"}.get(sys.platform, "librysquote.so")
        path = Path(__file__).resolve().parent / "native" / "build" / name
        if not path.is_file():
            return None
    try:
        lib = ct.CDLL(str(path))
        lib.rys_quote_abi_version.argtypes = []
        lib.rys_quote_abi_version.restype = ct.c_uint32
        if lib.rys_quote_abi_version() != 1:
            raise RuntimeError(f"Unsupported quote ABI in {path}")
        lib.rys_quote_batch_v1.argtypes = [
            ct.POINTER(_Market), ct.POINTER(_Bid), ct.c_size_t,
            ct.POINTER(_Offer), ct.c_size_t, ct.POINTER(_Result),
        ]
        lib.rys_quote_batch_v1.restype = ct.c_int32
    except (OSError, AttributeError) as error:
        raise RuntimeError(f"Cannot load quote ABI v1 from {path}: {error}") from error
    return lib


def backend_name():
    return "native" if _load(os.environ.get("RYS_QUOTE_LIBRARY")) is not None else "python"


def _number(value):
    # Sentinel reaches identical validation in either implementation.
    if type(value) not in (int, float):
        return math.nan
    try:
        return float(value)
    except OverflowError:
        return math.nan


def _row(values, length):
    if not isinstance(values, (tuple, list)) or len(values) != length:
        return (math.nan,) * length
    return tuple(map(_number, values))


def _fill_lot(bids, quantity):
    """Keep sub-ULP size decrements when walking a large lot through small bids."""
    remaining, tail, gross = quantity, 0., 0.
    for price, size in bids:
        if size > remaining or (size == remaining and tail <= 0.):
            return gross + (remaining * price + tail * price), True
        gross += size * price
        high = remaining - size
        low = ((remaining - high) - size) + tail
        remaining = high + low
        tail = (high - remaining) + low
    return gross, remaining == 0.


def bid_proceeds(bids, quantity):
    """Return proceeds for a complete sale or None if visible depth cannot fill it."""
    gross, full = _fill_lot(bids, quantity)
    return gross if full and math.isfinite(gross) else None


def _python_one(row, bids, pool_rate, productive, miner_fee, sale_fee):
    rate, rent, transfer, hours = row
    if not (all(map(math.isfinite, row)) and rate > 0 and hours > 0 and rent >= 0 and transfer >= 0):
        return Result(INVALID_OFFER)
    daily = rate * pool_rate * productive * (1 - miner_fee)
    total = rent + transfer / hours
    lot = daily * hours / 24
    if not (0 < daily < math.inf and 0 < lot < math.inf and total < math.inf):
        return Result(NUMERIC_RANGE)
    cost = total * 24 / daily
    if not math.isfinite(cost):
        return Result(NUMERIC_RANGE)
    gross, full = _fill_lot(bids, lot)
    if not math.isfinite(gross):
        return Result(NUMERIC_RANGE)
    if not full:
        return Result(INSUFFICIENT_DEPTH, total, daily, cost)
    revenue = gross * (1 - sale_fee) / hours
    profit = revenue - total
    daily_profit = profit * 24
    sale = revenue * 24 / daily
    payback = 60 * transfer / (revenue - rent) if revenue > rent else None
    if not all(map(math.isfinite, (revenue, profit, daily_profit, sale, payback or 0.))):
        return Result(NUMERIC_RANGE)
    return Result(OK, total, daily, cost, revenue, profit, daily_profit, sale, payback)


def quote_batch(offers, bids, *, unit, pool_rate, productive, miner_fee, sale_fee, backend="auto"):
    """Price (rate, hourly rent, one-time transfer, paid hours) tuples in one rate unit.

    Each output corresponds to its input. Economic amounts share one quote
    currency. Each offer independently draws from the full supplied order book.
    """
    if backend not in ("auto", "native", "python"):
        raise ValueError("Expected auto, native or python quote backend")
    lib = _load(os.environ.get("RYS_QUOTE_LIBRARY")) if backend != "python" else None
    if backend == "native" and lib is None:
        raise RuntimeError("Native quote library unavailable; build native/ or set RYS_QUOTE_LIBRARY")
    unit_id = UNITS.get(unit, -1)
    rows = [_row(row, 4) for row in offers]
    levels = [_row(level, 2) for level in bids]
    rate, productive, miner_fee, sale_fee = map(_number, (pool_rate, productive, miner_fee, sale_fee))
    if lib is not None:
        market = _Market(rate, productive, miner_fee, sale_fee, unit_id)
        book = (_Bid * len(levels))(*levels)
        inputs = _pack_offers(rows, unit_id)
        outputs = (_Result * len(rows))()
        lib.rys_quote_batch_v1(ct.byref(market), book, len(book), inputs, len(inputs), outputs)
        if _RESULT_FORMAT.size == ct.sizeof(_Result):
            return [Result(status, total, daily, cost, revenue, profit, day_profit, sale,
                           minutes if has_payback else None)
                    for status, has_payback, total, daily, cost, revenue, profit, day_profit, sale, minutes
                    in _RESULT_FORMAT.iter_unpack(outputs)]
        return [Result(r.status, r.total_hour, r.coins_day, r.cost_coin, r.revenue_hour,
                       r.profit_hour, r.daily_profit, r.sale_coin, r.payback_minutes if r.has_payback else None)
                for r in outputs]
    if (unit_id < 0 or not 0 < rate < math.inf or not 0 < productive <= 1
            or not 0 <= miner_fee < 1 or not 0 <= sale_fee < 1):
        return [Result(INVALID_MARKET)] * len(rows)
    previous = math.inf
    for price, size in levels:
        if not (0 < price < previous and 0 < size < math.inf):
            return [Result(INVALID_BOOK)] * len(rows)
        previous = price
    return [_python_one(row, levels, rate, productive, miner_fee, sale_fee) for row in rows]

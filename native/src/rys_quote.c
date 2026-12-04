#include "rys_quote.h"
#include <math.h>

static const double prefix[] = {1.0, 1e3, 1e6, 1e9, 1e12, 1e15};

static int unit_ok(int32_t unit) {
    return unit >= RYS_UNIT_BASE && unit <= RYS_UNIT_PETA;
}

static int positive(double x) { return isfinite(x) && x > 0.0; }
static int nonnegative(double x) { return isfinite(x) && x >= 0.0; }
static int fee_ok(double x) { return nonnegative(x) && x < 1.0; }

uint32_t rys_quote_abi_version(void) { return RYS_QUOTE_ABI_V1; }

static int32_t validate_market(const rys_market_v1 *market,
                               const rys_bid_v1 *bids, size_t n) {
    if (!unit_ok(market->rate_unit) || !positive(market->coins_per_unit_day) ||
        !positive(market->productive_fraction) || market->productive_fraction > 1.0 ||
        !fee_ok(market->miner_fee) || !fee_ok(market->sale_fee)) {
        return RYS_INVALID_MARKET;
    }
    for (size_t i = 0; i < n; ++i) {
        if (!positive(bids[i].price) || !positive(bids[i].quantity) ||
            (i && bids[i - 1].price <= bids[i].price)) {
            return RYS_INVALID_BOOK;
        }
    }
    return RYS_OK;
}

static rys_result_v1 quote_one(const rys_market_v1 *m, const rys_bid_v1 *bids,
                               size_t bid_count, const rys_offer_v1 *o) {
    rys_result_v1 r = {0};
    if (!unit_ok(o->work_unit) || !positive(o->work_rate) || !positive(o->hours) ||
        !nonnegative(o->rental_hour) || !nonnegative(o->transfer_cost)) {
        r.status = RYS_INVALID_OFFER;
        return r;
    }
    double rate = o->work_rate * (prefix[o->work_unit] / prefix[m->rate_unit]);
    r.coins_day = rate * m->coins_per_unit_day * m->productive_fraction * (1.0 - m->miner_fee);
    r.total_hour = o->rental_hour + o->transfer_cost / o->hours;
    double lot = r.coins_day * o->hours / 24.0;
    if (!positive(r.coins_day) || !positive(lot) || !nonnegative(r.total_hour)) {
        return (rys_result_v1){.status = RYS_NUMERIC_RANGE};
    }
    r.cost_coin = r.total_hour * 24.0 / r.coins_day;
    if (!nonnegative(r.cost_coin)) {
        return (rys_result_v1){.status = RYS_NUMERIC_RANGE};
    }

    double remaining = lot, tail = 0.0, gross = 0.0;
    for (size_t i = 0; i < bid_count; ++i) {
        double size = bids[i].quantity, price = bids[i].price;
        if (size > remaining || (size == remaining && tail <= 0.0)) {
            gross += remaining * price + tail * price;
            remaining = 0.0;
            break;
        }
        gross += size * price;
        /* Retain small fills that would round away when subtracted from a large
         * lot. At this point remaining >= size, so FastTwoSum applies. */
        double high = remaining - size;
        double low = ((remaining - high) - size) + tail;
        remaining = high + low;
        tail = (high - remaining) + low;
    }
    if (!isfinite(gross)) {
        return (rys_result_v1){.status = RYS_NUMERIC_RANGE};
    }
    if (remaining > 0.0) {
        r.status = RYS_INSUFFICIENT_DEPTH;
        return r;
    }
    r.revenue_hour = gross * (1.0 - m->sale_fee) / o->hours;
    r.profit_hour = r.revenue_hour - r.total_hour;
    r.daily_profit = r.profit_hour * 24.0;
    r.sale_coin = r.revenue_hour * 24.0 / r.coins_day;
    double operating = r.revenue_hour - o->rental_hour;
    if (operating > 0.0) {
        r.has_payback = 1;
        r.payback_minutes = 60.0 * o->transfer_cost / operating;
    }
    if (!isfinite(r.revenue_hour) || !isfinite(r.profit_hour) || !isfinite(r.daily_profit) ||
        !isfinite(r.sale_coin) || !isfinite(r.payback_minutes)) {
        return (rys_result_v1){.status = RYS_NUMERIC_RANGE};
    }
    return r;
}

int32_t rys_quote_batch_v1(const rys_market_v1 *market,
    const rys_bid_v1 *bids, size_t bid_count,
    const rys_offer_v1 *offers, size_t offer_count, rys_result_v1 *results) {
    if (offer_count > SIZE_MAX / sizeof(*results) || (!results && offer_count)) {
        return RYS_INVALID_ARGUMENT;
    }
    int32_t status = RYS_INVALID_ARGUMENT;
    if (market && (!bid_count || bids) && (!offer_count || offers) &&
        bid_count <= SIZE_MAX / sizeof(*bids) && offer_count <= SIZE_MAX / sizeof(*offers)) {
        status = validate_market(market, bids, bid_count);
    }
    for (size_t i = 0; i < offer_count; ++i) {
        results[i] = status == RYS_OK ? quote_one(market, bids, bid_count, &offers[i])
                                     : (rys_result_v1){.status = status};
    }
    return status;
}

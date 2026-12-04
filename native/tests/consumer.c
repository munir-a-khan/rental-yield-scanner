#include "rys_quote.h"
#include <math.h>
#include <stdio.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "failed line %d: %s\n", __LINE__, #x); return 1; } } while (0)

int main(void) {
    rys_market_v1 m = {24.0, 1.0, 0.0, 0.0, RYS_UNIT_GIGA};
    const rys_bid_v1 bids[] = {{2.0, 0.25}, {1.0, 1.0}};
    const rys_offer_v1 rows[] = {
        {1000.0, .5, .25, 1.0, RYS_UNIT_MEGA}, /* 1 GH/s; exactly one coin */
        {1.0, .5, .25, 1.0, RYS_UNIT_GIGA},
        {1.0, .5, .25, 2.0, RYS_UNIT_GIGA},    /* larger than available depth */
        {NAN, .5, .25, 1.0, RYS_UNIT_GIGA},
        {1.0, .5, .25, 1.0, 200}
    };
    rys_result_v1 r[5];
    CHECK(rys_quote_abi_version() == RYS_QUOTE_ABI_V1);
    CHECK(rys_quote_batch_v1(&m, bids, 2, rows, 5, r) == RYS_OK);
    CHECK(r[0].status == RYS_OK && r[0].coins_day == 24.0 && r[0].sale_coin == 1.25);
    CHECK(r[0].profit_hour == .5 && r[1].profit_hour == r[0].profit_hour);
    CHECK(r[0].has_payback && r[0].payback_minutes == 20.0);
    CHECK(r[2].status == RYS_INSUFFICIENT_DEPTH && r[2].cost_coin == .625 && r[2].sale_coin == 0.0);
    CHECK(r[3].status == RYS_INVALID_OFFER && r[4].status == RYS_INVALID_OFFER);
    CHECK(rys_quote_batch_v1(&m, NULL, 0, NULL, 0, NULL) == RYS_OK);
    CHECK(rys_quote_batch_v1(&m, NULL, 0, rows, 1, r) == RYS_OK && r[0].status == RYS_INSUFFICIENT_DEPTH);
    CHECK(rys_quote_batch_v1(&m, NULL, 1, rows, 5, r) == RYS_INVALID_ARGUMENT);
    CHECK(r[4].status == RYS_INVALID_ARGUMENT);
    CHECK(rys_quote_batch_v1(&m, bids, SIZE_MAX, rows, 5, r) == RYS_INVALID_ARGUMENT);
    rys_bid_v1 invalid[] = {{1, 1}, {2, 1}};
    CHECK(rys_quote_batch_v1(&m, invalid, 2, rows, 5, r) == RYS_INVALID_BOOK);
    CHECK(r[1].status == RYS_INVALID_BOOK && r[1].coins_day == 0);
    m.rate_unit = -1;
    CHECK(rys_quote_batch_v1(&m, bids, 2, rows, 5, r) == RYS_INVALID_MARKET);
    CHECK(r[4].status == RYS_INVALID_MARKET);
    puts("C consumer passed");
    return 0;
}

#ifndef RYS_QUOTE_H
#define RYS_QUOTE_H

#include <stddef.h>
#include <stdint.h>

#if defined(_WIN32) && defined(RYS_BUILD_DLL)
# define RYS_API __declspec(dllexport)
#else
# define RYS_API
#endif

#ifdef __cplusplus
extern "C" {
#endif

#define RYS_QUOTE_ABI_V1 1u

/* Each prefix scales work per second by 1,000. The caller supplies the same
 * asset and proof-of-work algorithm for every offer and the market rate.
 * Pearl counts MAC/s; the same decimal prefix convention applies. */
enum rys_work_unit {
    RYS_UNIT_BASE = 0, RYS_UNIT_KILO, RYS_UNIT_MEGA,
    RYS_UNIT_GIGA, RYS_UNIT_TERA, RYS_UNIT_PETA
};

enum rys_quote_status {
    RYS_OK = 0, RYS_INVALID_ARGUMENT, RYS_INVALID_MARKET, RYS_INVALID_BOOK,
    RYS_INVALID_OFFER, RYS_NUMERIC_RANGE, RYS_INSUFFICIENT_DEPTH
};

typedef struct {
    double coins_per_unit_day; /* positive pool payout per one rate_unit per day */
    double productive_fraction; /* (0, 1] of paid time */
    double miner_fee;          /* [0, 1), zero for an already net benchmark */
    double sale_fee;           /* [0, 1), charged against gross exchange proceeds */
    int32_t rate_unit;         /* enum rys_work_unit */
} rys_market_v1;

typedef struct {
    double price;              /* quote currency per one coin */
    double quantity;           /* visible base coin units */
} rys_bid_v1;

typedef struct {
    double work_rate;          /* positive throughput in work_unit per second */
    double rental_hour;        /* quote currency per paid hour including disk */
    double transfer_cost;      /* one-time session transfer charge, quote currency */
    double hours;              /* positive paid session length after contract caps */
    int32_t work_unit;         /* enum rys_work_unit */
} rys_offer_v1;

typedef struct {
    int32_t status;            /* enum rys_quote_status */
    int32_t has_payback;       /* 1 when revenue exceeds recurring rental cost */
    double total_hour;
    double coins_day;
    double cost_coin;
    double revenue_hour;
    double profit_hour;
    double daily_profit;
    double sale_coin;
    double payback_minutes;    /* one-time transfer recovery */
} rys_result_v1;

RYS_API uint32_t rys_quote_abi_version(void);

/* Independent candidate scenarios against one descending, unshared bid book.
 * No allocation, I/O or mutation except to caller-owned results. All input
 * doubles must be finite. Both arrays must have offer_count elements and must
 * not overlap inputs or each other. Null pointers are allowed for empty arrays.
 * An empty book has zero available depth. Each scenario requires full coverage.
 * A global validation failure returns its status and (where possible) initializes
 * every result to that status. RYS_OK means the batch was processed; inspect
 * each result.status. For RYS_INSUFFICIENT_DEPTH, total_hour, coins_day and
 * cost_coin are valid; all other unavailable numeric outputs are zero. */
RYS_API int32_t rys_quote_batch_v1(const rys_market_v1 *market,
    const rys_bid_v1 *bids, size_t bid_count,
    const rys_offer_v1 *offers, size_t offer_count, rys_result_v1 *results);

#ifdef __cplusplus
}
#endif
#endif

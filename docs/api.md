# Query a scan

The collector publishes its latest completed scan at `http://127.0.0.1:8787`. Each HTTP or CLI query reads one atomic dashboard generation. Queries use previously collected observations and make no calls to rental providers or exchanges. [Run the collector](run.md) · [OpenAPI specification](../openapi.json)

## Command line

Run these from the checkout. The CLI uses Python 3 and its standard library.

```sh
python3 cli.py status
python3 cli.py offers --coin PRL --state positive --limit 10 --json
python3 cli.py offers --gpu 'RTX 4090' --kind interruptible --limit 5
python3 cli.py windows --state closed --offset 25 --limit 25
python3 cli.py status --require-fresh --json
```

To query a different collector, set `SCANNER_URL` or pass `--url http://127.0.0.1:8790`. To inspect a saved standalone dashboard, pass `--snapshot /path/to/dashboard.html` to any command. The same option accepts raw scanner snapshot JSON containing `now`, `interval` and `rows`. In a Docker installation the default URL queries the active container, whose named volume may contain a newer scan than a host-side dashboard file.

Exit status is 0 on success, 1 for a service or file error and 2 for invalid arguments. With `--require-fresh`, a stale response is still printed and exits 3. Check `degraded` separately when availability of all price inputs matters.

## HTTP

| GET or HEAD endpoint | Response |
| --- | --- |
| `/api/v1/status` | Scan time, freshness, counts, available market data and settlement minima |
| `/api/v1/offers` | Modeled coin and rental offer pairs from the last scan |
| `/api/v1/windows` | Profitable observation windows captured in the last report |
| `/api/v1/openapi.json` | Machine-readable API contract |

```sh
curl -fsS 'http://127.0.0.1:8787/api/v1/status'
curl -fsS 'http://127.0.0.1:8787/api/v1/offers?coin=PRL&state=positive&limit=10'
curl -fsS 'http://127.0.0.1:8787/api/v1/windows?gpu=RTX%204090&state=open'
```

Offer and window queries accept exact `coin` (PRL, QTC, RVN, ERG or CFX), `gpu` (RTX 4090, RTX 5080 or RTX 5090) and `kind` (on-demand or interruptible). Offer states are `positive`, `negative`, `flat` and `unknown`. Window states are `open` and `closed`. Both endpoints accept `limit` from 1 to 100, default 25, and `offset` from 0 to 1,000,000, default 0. Duplicate, unknown and invalid parameters return HTTP 400. Status and specification endpoints take no parameters.

List responses contain `items`, `count` on this page, `total` matching items in this snapshot, `offset`, `limit` and `has_more`. Offers follow dashboard order. The report includes up to 500 windows, prioritizing open windows and ordering by last profitable observation. The status fields `window_count`, `open_count` and `closed_count` count the full local history. `available_windows` counts the rows present in the report. When fetching several pages, compare their `generated_at` values or use a saved dashboard for a fixed view.

Every data response includes `schema_version` (currently 1) and the snapshot metadata illustrated in this **synthetic response excerpt**.

```json
{
  "schema_version": 1,
  "resource": "status",
  "generated_at": 1800000000,
  "as_of": 1800000010,
  "age_seconds": 10,
  "interval_seconds": 60,
  "stale_after_seconds": 165,
  "stale": false,
  "degraded": true,
  "source_errors": ["PRL"],
  "unknown_count": 1
}
```

`generated_at` is the scan observation time and `as_of` is the query time. Timestamps throughout the API are Unix seconds in UTC. A scan is stale when its age exceeds two scan intervals plus 45 seconds, or its timestamp lies more than five seconds in the future. Stale snapshots remain readable with HTTP 200. A missing or invalid scan returns HTTP 503. Errors contain `schema_version` and an `error` object with `code` and `message`.

`degraded` means at least one input source failed or at least one offer valuation is unknown. `source_errors` contains source labels and `unknown_count` counts coin/offer pairs. One rental can yield multiple pairs. The `markets` field includes available pool and bid-book observation times (`pool_at`, `book_at`), default pool payout in coins, minimum order in coins, minimum order in quote currency and the quote currency. Missing numbers are null. Each offer's `rental_observed_at` records the source time for its rental quote.

`price_hour` covers rental and modeled disk. `total_hour` includes amortized transfer cost. `revenue_hour` and `profit_hour` are modeled USD per hour. `cost_coin` and `sale_coin` are USD per coin. `payback_minutes` measures estimated recovery of the one-time transfer charge. For interruptible offers, `min_bid` is the quoted minimum bid in USD per hour. `cash_timing` reports the modeled session output and available payout or order constraints. A positive `profit_hour` can coincide with a session below the payout minimum. [Pricing assumptions and limitations](methodology.md)

For a positive offer, `since` marks the first observation in the current window. Window `start` and `last` are the first and last confirmed profitable observation times. `seconds` is their difference and `samples` counts distinct provider observations. A single observation contributes zero seconds. `end` records when the collector detected closure. An open window has null `end` and null `reason`. A closure such as `left_results_unconfirmed` means the offer disappeared from the provider's bounded search results. Neither availability nor yield between observations is guaranteed.

## Python

From a Python process with the checkout on its import path, read and query one saved generation in memory. The function accepts the same filters and returns the HTTP JSON structure as a Python dictionary.

```python
from scanner_api import query_snapshot, read_snapshot

scan = read_snapshot("data/dashboard.html")
page = query_snapshot(scan, "offers", {"coin": "PRL", "state": "positive", "limit": 10})
if not page["stale"]:
    for offer in page["items"]:
        print(offer["gpu"], offer["profit_hour"], offer["cash_timing"])
```

`query_snapshot` raises `QueryError` for unsupported filters. `read_snapshot` raises `OSError` for file access failures and `SnapshotError` for an invalid report. The HTTP service, CLI and local Python interface use the same query and freshness rules. [C interface](library.md)

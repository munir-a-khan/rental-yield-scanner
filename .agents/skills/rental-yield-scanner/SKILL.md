---
name: rental-yield-scanner
description: Query a running Rental Yield Scanner or a saved scan to compare GPU rental economics, pool payouts and observed profitable offer durations for Pearl, Quantus, Ergo, Ravencoin and Conflux. Use for rental planning and read-only market analysis.
---

# Rental Yield Scanner

Use the scanner on the user's machine. The default origin is `http://127.0.0.1:8787`. A remote agent's loopback refers to its own machine. Use the project CLI with a user-supplied snapshot if the agent cannot reach the scanner.

1. Read `GET /api/v1/status`. Record the observation time, freshness and source errors. An empty list from a stale or partially observed market cannot establish that every offer lost money.
2. Query `GET /api/v1/offers?coin=PRL&state=positive&limit=10` for Pearl. Use `QTC`, `RVN`, `ERG` or `CFX` for other coins. Check `state=unknown&limit=1` and read `total` for that coin's unpriced count. To see near misses, omit the state filter. Match each offer by its coin, GPU, rental type and ID. When combining responses, verify their `generated_at` values match, or report the separate observation times.
3. Query `GET /api/v1/windows?coin=PRL&limit=25` for observed durations. Match the same offer ID and type. One sample spans zero seconds. A window describes visibility at a modeled profit. An acquired rental's future lifetime remains unknown.
4. Report the coin, rental price, modeled net per hour, sample count and observation time. For a per-coin margin, divide modeled net per hour by projected coins per hour. State the pool or exchange minimum when relevant and distinguish accrued coin value from realized proceeds. HTTP 503 means there is no usable scan yet.

From a scanner checkout, `python3 cli.py offers --coin PRL --state positive --json` performs the offer query. For a saved scan use the CLI's `--snapshot` option. Pagination, filters and the response schema are in `GET /api/v1/openapi.json`. The scanner exposes read-only planning data. Renting and wallet operations require separate tooling and authorization.

# Use RYS from C

`librysquote` prices caller-supplied, normalized rental offers against one market's order book. It runs in-process without a network connection, wallet or account. `librysclient` queries live results from an RYS collector running on the same machine. The collector maintains provider adapters, fresh pool data and historical windows for all five coins.

## Build and install

Use a C11 compiler and CMake. The live client requires libcurl development headers. The optional tests use Python 3. A project with only pricing requirements can build the quote library with `make -C native` or configure CMake with `-DRYS_BUILD_CLIENT=OFF`. On Apple Silicon, set `-DCMAKE_OSX_ARCHITECTURES=arm64` when using an Intel build of CMake to target native callers.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=ON
cmake --build build --parallel
ctest --test-dir build --output-on-failure
cmake --install build --prefix "$HOME/.local"
```

Projects including this repository with `add_subdirectory` can link the CMake targets `rysquote`, `rysquote_static` or `rysclient`. For a preinstalled library, use the installed include and library directories and link with `-lrysquote` or `-lrysclient`. The dynamic loader must have access to the shared library. [Quote interface](../native/include/rys_quote.h) · [Live client interface](../client/rys_client.h)

## Price offers offline

Provide the pool's coin payout per work unit per day, the productive fraction, miner fee, sale fee, and bids from highest to lowest. Each offer includes its work rate and unit, rental rate including disk, one-time transfer cost and paid duration. Use the benchmark's fee convention consistently. Each row is valued as an alternative use of the same book. A combined fleet sale requires pricing its combined output.

`rys_quote_batch_v1` returns one result per offer and a batch status. Check both before reading the financial fields. Insufficient bid depth leaves profit unavailable. All times and price units are specified in the header. [Compilable consumer with numeric examples](../native/tests/consumer.c)

## Query live results

Start `docker compose up -d` or `python3 service.py` in the checkout. Run `./build/client/rys-live` to print the JSON response for up to ten positive Pearl offers. Its optional arguments are the local port and page offset. Use `rys_client_query_page_v1` to continue a list while its `has_more` field is true. Check that `generated_at` matches across pages. The example exits nonzero on an HTTP or transport error. A successfully returned snapshot may be stale or have missing markets.

A C caller opens a client with `rys_client_open_v1(8787)`, calls `rys_client_query_v1` with `RYS_STATUS`, `RYS_OFFERS` or `RYS_WINDOWS`, then frees the response with `rys_response_free_v1`. Reuse a handle for sequential requests and close it with `rys_client_close_v1`. The live client returns owned, length-delimited JSON and supplies connect and total timeouts. The HTTP API supports additional filters and pagination. [C client example](../client/example.c) · [HTTP contract](../openapi.json) · [libcurl write callback](https://curl.se/libcurl/c/CURLOPT_WRITEFUNCTION.html)

## Use the agent skill

The standard Agent Skills directory lives at `.agents/skills/rental-yield-scanner`. Agents that discover repository skills can use it from this checkout. To use it across projects, install that folder in the skill directory your host supports. A tool with access to HTTP can read `http://127.0.0.1:8787/api/v1/openapi.json` and call the same endpoints. Loopback is local to the process making the request. [Skill](../.agents/skills/rental-yield-scanner/SKILL.md) · [Agent Skills format](https://agentskills.io/specification)

# C11 rental quote library

`librysquote` prices a batch of independent GPU rental scenarios against a single spot bid book. It uses caller-owned memory and makes no network requests. The ABI v1 types and function declarations are in [rys_quote.h](include/rys_quote.h). A standalone [C consumer](tests/consumer.c) demonstrates mixed units, multiple bids, and per-offer errors.

## Build and install

On Linux or macOS with a C compiler and Make, run these commands from the repository root.

```sh
make -C native test
make -C native install PREFIX="$HOME/.local"
cc -std=c11 -I"$HOME/.local/include" native/tests/consumer.c \
    "$HOME/.local/lib/librysquote.a" -o /tmp/rys-quote-consumer
/tmp/rys-quote-consumer
```

The CMake targets are `rysquote` (shared) and `rysquote_static` (static). Projects can use `add_subdirectory(native)` and link one target. To build and test the library on its own, use a separate build directory.

```sh
cmake -S native -B native/build/cmake -DBUILD_TESTING=ON
cmake --build native/build/cmake --config Release
ctest --test-dir native/build/cmake -C Release --output-on-failure
```

## Price a session

An offer provides the throughput and its unit, the recurring rental cost per paid hour, a one-time transfer charge, and paid hours. The market specifies a pool payout per unit per day, productive fraction, miner fee and sale fee. Use one coin, algorithm and quote currency per batch. The library converts decimal unit prefixes between an offer and its pool feed. Callers are responsible for the algorithm and currency identity, GPU power compatibility, contract duration, and source freshness.

For example, 1,000 MH/s equals 1 GH/s. If the pool pays 24 coins per GH/s per day and the GPU runs productively for its entire one-hour session with no miner fee, it earns 1 coin. Selling 0.25 coins at $2 and 0.75 coins at $1 yields $1.25 before exchange fees. With a $0.50 rental and $0.25 transfer charge, the projected session profit is $0.50.

The book must be in strictly descending price order. Each scenario can use the full book. Pricing a fleet that sells together requires aggregating its intended sale quantity. A global nonzero return denotes malformed batch arguments, market parameters or book. On success, inspect each result's status. If depth is insufficient, the result retains acquisition cost and projected coin output, and its proceeds fields are unavailable. The library uses binary64 arithmetic. Cross-language callers should choose tolerances suitable for the scale of their figures.

## Scanner integration

The scanner groups offers by coin and makes one library call for each available market with compatible GPU profiles. `economics.evaluate_batch(..., backend="native")` requests the C implementation explicitly. The default `auto` uses the shared library under `native/build` when present and otherwise uses the Python implementation. `RYS_QUOTE_LIBRARY` can specify an absolute shared-library path. An incompatible library or an unusable explicit path raises an error. The single-offer `economics.evaluate` entry point remains available.

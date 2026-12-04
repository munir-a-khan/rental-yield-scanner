# Pricing performance

The native library prices independent rental scenarios against the same bid book. The scanner sends one batch per coin. Python still matches a GPU to a benchmark, constructs the result dictionaries, reads the remote sources, records observation windows and writes the dashboard. Timing `rys_quote_batch_v1` on preallocated C arrays would omit several costs paid by Python users. [C ABI](../native/include/rys_quote.h) · [Python binding](../native_quote.py) · [CPython foreign function interface](https://docs.python.org/3/library/ctypes.html)

## Measured results

Median elapsed milliseconds to produce complete quote rows on an Apple M2 with 8 GiB RAM, macOS 15.3.2, CPython 3.15.2 and Apple Clang 15.0.0 (`-O2 -ffp-contract=off`). Each median covers nine samples of five batches. “Native” includes both directions of conversion at the Python/C boundary. “Earlier scalar” is the scanner before the native library and its stricter depth checks.

| Scenario | Result rows | Earlier scalar Python | Current Python | Native via Python |
| --- | ---: | ---: | ---: | ---: |
| 60 offers, 1 bid level | 300 | 0.635 ms | 1.002 ms | 0.870 ms |
| 60 offers, 50 bid levels | 300 | 1.696 ms | 2.614 ms | 1.389 ms |
| 600 offers, 1 bid level | 3,000 | 12.488 ms | 19.214 ms | 16.291 ms |
| 600 offers, 50 bid levels | 3,000 | 34.377 ms | 44.806 ms | 19.814 ms |
| Public snapshot, 247 offers | 1,235 | 3.916 ms | 6.421 ms | 5.589 ms |

For 3,000 rows, native pricing was **2.26× as fast as current Python** on deep books and **1.18×** on one-level books. The earlier scalar implementation was fastest on the shallow fixtures and the public snapshot. For 600 normalized Pearl inputs with 50 levels, the lower-level binding took 1.565 ms against Python's 6.164 ms (3.94×). That measurement includes packing and unpacking and excludes GPU matching and result-dictionary construction.

A fresh Python process running five samples of three batches reproduced the ordering. The 3,000-row native ratios were 2.03× for deep books and 1.17× for one level. The normalized deep Pearl ratio was 4.01×.

One public collection took **2.614 s elapsed** and **0.138 s of Python-process CPU** for six rental source groups and five markets, with zero reported source errors. Repricing its retained records with C saved 0.832 ms against current Python, around **0.03% of collection plus pricing time**. The elapsed gap also includes scheduling and any external process work. Database and dashboard writes are outside this measurement. Changes in endpoint response times and order-book depth can outweigh the entire pricing saving. [Amdahl on the effect of optimizing one portion of a workload](https://www.cs.cmu.edu/~18742/papers/Amdahl1967.pdf)

## Reproduce

From the repository root, build the library and run the offline benchmark. A C compiler, Make and Python 3 are sufficient on macOS or Linux. The benchmark explicitly selects each backend and stops on a missing native library or disagreeing results.

```sh
make -C native test
python3 benchmarks/quotes.py
```

To include the earlier scalar implementation, use a checkout containing the pre-native revision. The optional public poll makes one unauthenticated collection against the scanner's normal sources, retains the returned records in memory, then reuses those exact records for all selected implementations. It prints aggregate counts and timings.

```sh
git show b442acead004c41e50362b65a14e578ca1f82d6c:economics.py > /tmp/rys-before-native.py
python3 benchmarks/quotes.py --legacy /tmp/rys-before-native.py --public-poll
```

The synthetic fixtures cover 60 and 600 rental offers, each evaluated for five coins. In the shallow case one generous bid covers each valid sale. In the 50-level case each bid covers only 0.018 synthetic coins, so the scanner walks multiple levels and returns `unknown` for sales that exceed the book. Both include short and expired contracts, flagged offers and insufficient GPU power. The separate normalized PRL case starts with 600 pricing tuples for one coin and includes input and output conversion across the Python/C boundary. A larger ratio of Python time to C time indicates a faster native path. [Benchmark source](../benchmarks/quotes.py)

Each engine runs before timing. The harness checks named states, missing values and complete economic rows, with relative and absolute tolerances of `1e-12` on finite numeric outputs. Fixture construction and parity checking sit outside the timer. Each timed call includes allocation and disposal of the result data. The benchmark rotates the order of engines, leaves garbage collection on, reports the median and range of elapsed samples, and measures process CPU separately. System load and thermal conditions affect short timings. Repeat the test on the deployment architecture before using the ratios for capacity planning. [Python clock definitions](https://docs.python.org/3/library/time.html#time.perf_counter_ns) · [Python benchmarking guidance](https://pyperf.readthedocs.io/en/stable/run_benchmark.html)

## Numeric behavior

The supplied Make and CMake builds disable floating-point contraction for GCC and Clang. This preserves separate rounding of multiplication and addition where CPython performs two operations. [Clang floating-point modes](https://clang.llvm.org/docs/UsersManual.html#controlling-floating-point-behavior)

Both implementations process descending price levels, take at most the available quantity at each price, then apply the selling fee to the gross proceeds. When a fill is tiny compared to the remaining order, subtracting it can lose the fill to rounding. The kernel and fallback carry the rounding residual into the next level. This protects the depth check when several small bids contribute to a large sale. A positive unfilled remainder makes the quote unavailable. The historical scalar version allowed shortages within `quantity × 1e-12`, which could amount to a whole coin on a trillion-coin lot. [Rump, Ogita and Oishi on FastTwoSum, algorithm 2.5](https://www.tuhh.de/ti3/paper/rump/RuOgOi08.pdf) · [Kernel implementation](../native/src/rys_quote.c)

Decimal prices and quantities still enter these calculations as binary floating-point approximations. Reconciling invoice totals and venue order precision requires the original settlement quantities and rules. [Python floating-point arithmetic](https://docs.python.org/3/tutorial/floatingpoint.html)

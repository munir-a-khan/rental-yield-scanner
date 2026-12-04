"""Time identical synthetic or public, in-memory inputs through each quote backend."""
import argparse
from collections import Counter
import json
import math
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import economics


def fixtures(count, depth):
    """A repeatable mix of full-power GPUs, short contracts and unpriceable offers."""
    offers = []
    for i in range(count):
        gpu = economics.GPUS[i % len(economics.GPUS)]
        offers.append(dict(id=f'demo-{i}', provider='Fixture', gpu=gpu, kind=('on-demand', 'interruptible')[i % 2],
                           power_w=100 if i % 17 == 0 else 600, flags=['demo flag'] if i % 19 == 0 else [],
                           price_hour=.04 + (i % 31) * .004, down_gb=.001 + (i % 5) * .001, up_gb=.004,
                           max_hours=(0, 1.25, 3.5, None)[i % 4] if i % 11 == 0 else None))
    markets = {}
    for coin in economics.COINS:
        reference_rate = economics.PROFILES[coin, 'RTX 4090'][0].rate
        markets[coin] = {'coins_per_unit_day': 4 / reference_rate,
                         'bids': [(1 - i * .001, 10 if depth == 1 else .018) for i in range(depth)]}
    return offers, markets


def batch(offers, markets, settings, backend):
    return [row for coin in economics.COINS
            for row in economics.evaluate_batch(offers, coin, markets.get(coin), settings, backend=backend)]


def load_legacy(path):
    import importlib.util
    spec = importlib.util.spec_from_file_location('rys_benchmark_legacy', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def same(left, right):
    if isinstance(left, float) and isinstance(right, float):
        return math.isclose(left, right, rel_tol=1e-12, abs_tol=1e-12)
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(same(left[k], right[k]) for k in left)
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    return left == right


def timed(methods, repeats, loops):
    # Verify complete public rows before timing; explicit 'native' must return or raise.
    reference = methods['python']()
    for name, method in methods.items():
        actual = method()
        if not same(actual, reference):
            raise RuntimeError(f'{name} disagrees with the Python rows')
    del actual, reference
    times = {name: [] for name in methods}
    names = list(methods)
    for i in range(repeats):
        # Rotate which backend goes first to reduce one-sided warmup or scheduler bias.
        first = i % len(names)
        for name in names[first:] + names[:first]:
            method = methods[name]
            start, cpu_start = time.perf_counter_ns(), time.process_time_ns()
            for _ in range(loops):
                method()
            elapsed, cpu = time.perf_counter_ns() - start, time.process_time_ns() - cpu_start
            times[name].append((elapsed / loops / 1_000_000, cpu / loops / 1_000_000))
    return times


def report(name, offers, markets, settings, legacy, repeats, loops):
    methods = {backend: (lambda b=backend: batch(offers, markets, settings, b)) for backend in ('python', 'native')}
    if legacy:
        methods['legacy'] = lambda: [legacy.evaluate(offer, coin, markets.get(coin), settings)
                                     for coin in economics.COINS for offer in offers]
    counts = dict(sorted(Counter(row['state'] for row in methods['python']()).items()))
    print(f'\n{name}: {len(offers)} offers × {len(economics.COINS)} coins, results {counts}')
    print_times(timed(methods, repeats, loops))


def print_times(times):
    medians = {}
    for key, pairs in times.items():
        elapsed, cpu = zip(*pairs)
        medians[key] = statistics.median(elapsed)
        print(f'  {key:<7} median {medians[key]:9.3f} ms wall, {statistics.median(cpu):.3f} ms CPU, '
              f'wall range {min(elapsed):.3f}–{max(elapsed):.3f} ms')
    print(f'  Python/C time ratio: {medians["python"] / medians["native"]:.2f}x')


def kernel_report(depth, settings, repeats, loops):
    from native_quote import quote_batch
    # Already-normalized PRL inputs isolate the batch binding. Tuple-to-C conversion,
    # the native call and conversion back into result records are inside each sample.
    inputs, markets = fixtures(600, depth)
    offers = [(economics.PROFILES['PRL', row['gpu']][0].rate, row['price_hour'], .006,
               row['max_hours'] if row['max_hours'] is not None else 6.0) for row in inputs]
    market = markets['PRL']

    def quote(backend):
        return quote_batch(offers, market['bids'], unit='TH/s', pool_rate=market['coins_per_unit_day'],
                           productive=settings['productive'], miner_fee=0., sale_fee=settings['sell_fee'], backend=backend)
    print(f'\nNormalized PRL batch, 600 offers, {depth} level(s)')
    print_times(timed({backend: (lambda b=backend: quote(b)) for backend in ('python', 'native')}, repeats, loops))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeats', type=int, default=9, help='number of timed samples per backend')
    parser.add_argument('--loops', type=int, default=5, help='batches per sample')
    parser.add_argument('--legacy', type=Path, help='optional trusted pre-native economics.py for a scalar comparison')
    parser.add_argument('--public-poll', action='store_true', help='also time one read-only public collection, then reprice it in memory')
    args = parser.parse_args()
    if args.repeats < 1 or args.loops < 1:
        parser.error('repeats and loops must be positive')
    settings = economics.validate_settings(json.loads((ROOT / 'settings.json').read_text()))
    legacy = load_legacy(args.legacy) if args.legacy else None
    print(f'{platform.python_implementation()} {platform.python_version()}, {platform.system()} {platform.machine()}; '
          f'{args.repeats} samples × {args.loops} batches')
    for count in (60, 600):
        for depth in (1, 50):
            report(f'Synthetic {depth}-level book', *fixtures(count, depth), settings, legacy, args.repeats, args.loops)
    for depth in (1, 50):
        kernel_report(depth, settings, args.repeats, args.loops)
    if args.public_poll:
        from scan import collect
        start, cpu = time.perf_counter(), time.process_time()
        _, groups, markets, errors = collect(settings['interval'])
        elapsed, used = time.perf_counter() - start, time.process_time() - cpu
        print(f'\nPublic collection: {elapsed:.3f} s wall, {used:.3f} s process CPU; '
              f'{len(groups)} rental groups, {len(markets)} markets, {len(errors)} source errors')
        offers = [offer for group in groups.values() for offer in group['offers']]
        if offers and markets:
            report('Public snapshot', offers, markets, settings, legacy, args.repeats, args.loops)


if __name__ == '__main__':
    main()

"""Read the scanner's atomic report and query its versioned, read-only public fields."""

from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import re
import stat
from threading import Lock
import time
from urllib.parse import parse_qsl

from economics import COINS, GPUS


VERSION = 1
KINDS = ('on-demand', 'interruptible')
STATES = ('positive', 'negative', 'flat', 'unknown')
MAX_BYTES = 32 * 1024 * 1024
MAX_PAGE = 100
FOOTER = b'\n<!-- rys-json-v1 %016x %016x -->\n'
FOOTER_SIZE = len(FOOTER % (0, 0))
SCRIPT_TAG = b'<script id="scan-data" type="application/json">'
WINDOW_REASONS = frozenset('''absent_from_eligible_results conflicting_offer_rows economics_policy_changed
    economics_unavailable invalid_rental_timestamp left_results_unconfirmed no_longer_profitable
    observation_gap poll_interval_changed polling_gap rental_source_unavailable rental_timestamp_regressed
    stale_or_future_rental_quote'''.split())


class QueryError(ValueError):
    """An invalid query parameter. Its message is safe to return to a client."""


class SnapshotError(ValueError):
    """The report cannot supply a valid scanner snapshot."""


def _number(value):
    if type(value) not in (int, float):
        return None
    try:
        return value if math.isfinite(value) else None
    except OverflowError:
        return None


@contextmanager
def _open_regular(path):
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_BYTES:
            raise SnapshotError('Snapshot is empty, oversized or not a regular file')
        yield stream, info


def _decode(stream, size):
    raw = None
    if size >= FOOTER_SIZE:
        stream.seek(-FOOTER_SIZE, os.SEEK_END)
        footer = stream.read(FOOTER_SIZE)
        if footer.startswith(b'\n<!-- rys-json-v1 '):
            match = re.fullmatch(rb'\n<!-- rys-json-v1 ([0-9a-f]{16}) ([0-9a-f]{16}) -->\n', footer)
            if not match:
                raise SnapshotError('Invalid report index')
            offset, length = (int(v, 16) for v in match.groups())
            if not length or offset + length > size - FOOTER_SIZE:
                raise SnapshotError('Invalid report index range')
            stream.seek(offset)
            raw = stream.read(length)
    if raw is None:
        stream.seek(0)
        raw = stream.read(size)
        if raw.lstrip().startswith(b'<'):
            _, found, rest = raw.partition(SCRIPT_TAG)
            raw, closing, _ = rest.partition(b'</script>')
            if not found or not closing:
                raise SnapshotError('Legacy dashboard has no scanner payload')
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise SnapshotError('Invalid snapshot JSON') from exc
    if (not isinstance(data, dict) or _number(data.get('now')) is None or data['now'] <= 0
            or _number(data.get('interval')) is None or data['interval'] <= 0
            or not isinstance(data.get('rows'), list) or not isinstance(data.get('windows', []), list)
            or not isinstance(data.get('status', []), list) or not isinstance(data.get('market_info', {}), dict)
            or any(not isinstance(row, dict) for row in data['rows'])
            or any(not isinstance(row, dict) for row in data.get('windows', []))):
        raise SnapshotError('Invalid scanner snapshot shape')
    return data


def read_snapshot(path):
    """Read one standalone dashboard (including older reports) or saved raw scanner JSON."""
    with _open_regular(Path(path)) as (stream, info):
        return _decode(stream, info.st_size)


class SnapshotCache:
    """Keep one decoded generation. All filters and age calculations run per request."""
    def __init__(self, path):
        self.path = Path(path)
        self._lock = Lock()
        self._key = None
        self._data = None

    def read(self):
        with self._lock, _open_regular(self.path) as (stream, info):
            key = (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size)
            if key != self._key:
                self._data = _decode(stream, info.st_size)
                self._key = key
            return self._data


def parse_query(text):
    try:
        pairs = parse_qsl(text, keep_blank_values=True, strict_parsing=True, max_num_fields=8, errors='strict')
    except (UnicodeError, ValueError) as exc:
        raise QueryError('Malformed query string') from exc
    if len(dict(pairs)) != len(pairs):
        raise QueryError('Duplicate query parameter')
    return dict(pairs)


def validate_query(resource, params):
    """Reject unsupported options and return normalized pagination and filters."""
    if resource not in ('status', 'offers', 'windows'):
        raise QueryError('Unknown API resource')
    allowed = set() if resource == 'status' else {'coin', 'gpu', 'kind', 'state', 'limit', 'offset'}
    if set(params) - allowed:
        raise QueryError('Unsupported query parameter')
    enums = {'coin': COINS, 'gpu': GPUS, 'kind': KINDS,
             'state': STATES if resource == 'offers' else ('open', 'closed')}
    normalized = {}
    for name, values in enums.items():
        if name in params:
            value = params[name]
            if not isinstance(value, str) or value not in values:
                raise QueryError(f'Invalid {name}. Allowed values: {", ".join(values)}')
            normalized[name] = value
    for name, default, minimum, maximum in (('limit', 25, 1, MAX_PAGE), ('offset', 0, 0, 1000000)):
        value = str(params.get(name, default))
        if not re.fullmatch(r'[0-9]{1,7}', value) or not minimum <= int(value) <= maximum:
            raise QueryError(f'{name} must be an integer from {minimum} to {maximum}')
        normalized[name] = int(value)
    return normalized


def _state(row, resource):
    if resource == 'windows':
        return 'open' if row.get('end') is None else 'closed'
    return row['state'] if row.get('state') in STATES else 'unknown'


def _reason(row, resource):
    if resource == 'windows' and row.get('end') is None:
        return None
    raw = row.get('reason')
    if not isinstance(raw, str) or not raw:
        return None
    if resource == 'windows':
        return raw if raw in WINDOW_REASONS else 'other'
    # Provider exception text, paths and raw source responses are never exposed.
    for prefix, code in (('No verified GPU benchmark', 'benchmark_unavailable'), ('Power ceiling', 'power_limit'),
                         ('Fresh pool rate', 'market_unavailable'), ('Insufficient visible bids', 'insufficient_bid_depth'),
                         ('Advertised contract', 'contract_expired'), ('No fresh', 'unconfirmed_observation')):
        if raw.startswith(prefix):
            return code
    return 'source_or_offer_unavailable'


def _cash_timing(value, coin):
    if value == 'Session output unknown':
        return value
    if not isinstance(value, str) or len(value) > 255 or coin not in COINS:
        return None
    prefix, separator, suffix = value.partition(' · ')
    amount = r'[0-9]+(?:\.[0-9]+)?(?:e[+-]?[0-9]+)?'
    allowed = {'below pool payout', 'below order minimum', 'session bid depth insufficient',
               'order rules unknown', 'pool threshold unknown', 'size clears minima, payout timing varies'}
    if not separator or not re.fullmatch(fr'{amount} {re.escape(coin)} in {amount} h', prefix):
        return None
    if suffix in allowed or all(reason in allowed for reason in suffix.split(', ')):
        return value
    return None


def _market_info(coin, market):
    rules = market.get('settlement')
    if not isinstance(rules, dict):
        rules = {}
    return {'coin': coin, 'pool_at': _number(market.get('pool_time')), 'book_at': _number(market.get('book_time')),
            'payout_default': _number(rules.get('payout_default')), 'order_min_coins': _number(rules.get('order_min_coins')),
            'order_min_quote': _number(rules.get('order_min_quote')),
            'quote_currency': rules.get('quote_currency') if rules.get('quote_currency') in ('USD', 'USDT') else None}


def _item(row, resource):
    offer_id = str(row.get('id', ''))
    data = {'id': offer_id if re.fullmatch(r'[0-9]{1,32}', offer_id) else None,
            'coin': row.get('coin') if row.get('coin') in COINS else None,
            'gpu': row.get('gpu') if row.get('gpu') in GPUS else None,
            'kind': row.get('kind') if row.get('kind') in KINDS else None,
            'state': _state(row, resource), 'reason': _reason(row, resource)}
    if resource == 'offers':
        data['provider'] = 'Vast.ai' if row.get('provider') == 'Vast.ai' else None
        data['cash_timing'] = _cash_timing(row.get('cash_timing'), data['coin'])
        fields = ('price_hour', 'total_hour', 'revenue_hour', 'profit_hour', 'coins_day', 'session_hours',
                  'rental_observed_at', 'cost_coin', 'sale_coin', 'payback_minutes', 'min_bid', 'since', 'seconds', 'samples')
    else:
        fields = ('start', 'last', 'end', 'seconds', 'samples', 'peak_profit')
    data.update({name: _number(row.get(name)) for name in fields})
    return data


def query_snapshot(snapshot, resource='status', params=None, *, now=None):
    """Evaluate a version-1 local API query without HTTP. Row order follows the report."""
    filters = validate_query(resource, {} if params is None else params)
    now = time.time() if now is None else now
    observed = snapshot['now']
    interval = snapshot['interval']
    age = now - observed
    threshold = 2 * interval + 45
    rows = snapshot['rows']
    counts = dict.fromkeys(STATES, 0)
    for row in rows:
        counts[_state(row, 'offers')] += 1
    sources = set(COINS) | {f'{g} / {kind}' for g in GPUS for kind in KINDS}
    raw_errors = snapshot.get('status', [])
    labels = {entry.partition(':')[0] if isinstance(entry, str) and entry.partition(':')[0] in sources else 'source'
              for entry in raw_errors}
    result = {'schema_version': VERSION, 'resource': resource, 'generated_at': observed, 'as_of': now,
              'age_seconds': round(age, 3), 'interval_seconds': interval, 'stale_after_seconds': threshold,
              'stale': not -5 <= age <= threshold, 'degraded': bool(labels or counts['unknown']),
              'source_errors': sorted(labels), 'unknown_count': counts['unknown']}
    windows = snapshot.get('windows', [])
    if resource == 'status':
        markets = snapshot.get('market_info', {})
        listed_open = sum(_state(w, 'windows') == 'open' for w in windows)
        result.update(offer_count=len(rows), priced_count=len(rows) - counts['unknown'], state_counts=counts,
                      polls=_number(snapshot.get('polls')) or 0, started_at=_number(snapshot.get('started_at')),
                      window_count=_number(snapshot.get('window_count', len(windows))),
                      open_count=_number(snapshot.get('open_count', listed_open)),
                      closed_count=_number(snapshot.get('closed_count', len(windows) - listed_open)),
                      available_windows=len(windows), markets=[_market_info(coin, market) for coin, market in sorted(markets.items())
                                                            if coin in COINS and isinstance(market, dict)])
        return result
    limit = filters.pop('limit')
    offset = filters.pop('offset')
    matched = []
    for row in rows if resource == 'offers' else windows:
        if all((_state(row, resource) if k == 'state' else row.get(k)) == v for k, v in filters.items()):
            matched.append(row)
    page = [_item(row, resource) for row in matched[offset:offset + limit]]
    result.update(count=len(page), total=len(matched), limit=limit, offset=offset,
                  has_more=offset + len(page) < len(matched), items=page)
    return result

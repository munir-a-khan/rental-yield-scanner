#!/usr/bin/env python3
"""Query the Rental Yield Scanner service or a saved scan. Python standard library only."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from scanner_api import COINS, GPUS, KINDS, STATES, VERSION, QueryError, query_snapshot, read_snapshot, validate_query


DEFAULT_URL = 'http://127.0.0.1:8787'


def _parser():
    common = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    source = common.add_mutually_exclusive_group()
    source.add_argument('--url', metavar='BASE_URL', help='Scanner service, default http://127.0.0.1:8787')
    source.add_argument('--snapshot', type=Path, metavar='FILE', help='Read a saved dashboard.html or raw scanner JSON')
    common.add_argument('--json', action='store_true', help='Print the versioned JSON response')
    common.add_argument('--require-fresh', action='store_true', help='Exit 3 for a stale snapshot')
    parser = argparse.ArgumentParser(description=__doc__, parents=[common])
    commands = parser.add_subparsers(dest='resource', required=True)
    commands.add_parser('status', parents=[common], help='Show scan freshness, market coverage and counts')
    for resource, description in [('offers', 'Query modeled coin/offer pairs'), ('windows', 'Query observed positive windows')]:
        p = commands.add_parser(resource, parents=[common], help=description)
        p.add_argument('--coin', choices=COINS)
        p.add_argument('--gpu', choices=GPUS)
        p.add_argument('--kind', choices=KINDS)
        p.add_argument('--state', choices=STATES if resource == 'offers' else ('open', 'closed'))
        p.add_argument('--limit', type=int, help='Rows per page (1–100, default 25)')
        p.add_argument('--offset', type=int, help='Number of matching rows to skip')
    return parser


def _url(base, resource, params):
    parts = urlsplit(base)
    if (parts.scheme not in ('http', 'https') or not parts.hostname or parts.username is not None
            or parts.password is not None or parts.query or parts.fragment):
        raise QueryError('Use an HTTP(S) scanner base URL without credentials, query or fragment')
    return base.rstrip('/') + '/api/v1/' + resource + ('?' + urlencode(params) if params else '')


def _remote(base, resource, params):
    req = Request(_url(base, resource, params), headers={'Accept': 'application/json'})
    with urlopen(req, timeout=10) as handle:
        payload = handle.read(2_000_001)
    if len(payload) > 2_000_000:
        raise ValueError('Scanner response is too large')
    result = json.loads(payload)
    if not isinstance(result, dict) or result.get('schema_version') != VERSION or result.get('resource') != resource:
        raise ValueError('Service did not return the requested version-1 scan resource')
    return result


def _money(value):
    return f'{value:.4f}' if value is not None else '—'


def _table(headers, rows):
    widths = [max([len(label), *(len(row[index]) for row in rows)]) for index, label in enumerate(headers)]
    for row in [headers, *rows]:
        print('  '.join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip())


def _print(result):
    stamp = datetime.fromtimestamp(result['generated_at'], timezone.utc).isoformat(timespec='seconds')
    print(f"{stamp}  {'STALE' if result['stale'] else 'fresh'}  |  "
          f"{'degraded' if result['degraded'] else 'no reported gaps'}  |  {result['unknown_count']} unknown rows")
    if result['source_errors']:
        print('Sources unavailable: ' + ', '.join(result['source_errors']))
    resource = result['resource']
    if resource == 'status':
        counts = result['state_counts']
        print(f"{result['offer_count']} coin/offer pairs  |  {counts['positive']} positive  |  "
              f"{counts['negative']} negative  |  {counts['flat']} flat")
        print(f"{result['polls']} polls  |  {result['open_count']} open windows  |  {result['closed_count']} closed")
        return
    print(f"{result['count']} of {result['total']} matching rows  |  offset {result['offset']}")
    if not result['items']:
        return
    rows = []
    for row in result['items']:
        identity = [str(row[k] or '—') for k in ('coin', 'gpu', 'kind', 'id', 'state')]
        if resource == 'offers':
            rows.append(identity + [_money(row['total_hour']), _money(row['revenue_hour']), _money(row['profit_hour'])])
        else:
            rows.append(identity + [str(row['seconds']), str(row['samples']), _money(row['peak_profit'])])
    extra = ['Cost USD/h', 'Sales USD/h', 'Net USD/h'] if resource == 'offers' else ['Observed s', 'Samples', 'Peak USD/h']
    _table(['Coin', 'GPU', 'Rental', 'Offer', 'State', *extra], rows)


def main(argv=None):
    parser = _parser()
    args = vars(parser.parse_args(argv))
    if 'url' in args and 'snapshot' in args:
        parser.error('Choose one of --url and --snapshot')
    params = {key: args[key] for key in ('coin', 'gpu', 'kind', 'state', 'limit', 'offset') if args.get(key) is not None}
    resource = args['resource']
    try:
        validate_query(resource, params)
        if 'snapshot' in args:
            result = query_snapshot(read_snapshot(args['snapshot']), resource, params)
        else:
            result = _remote(args.get('url', os.environ.get('SCANNER_URL', DEFAULT_URL)), resource, params)
    except (HTTPError, URLError, OSError, ValueError) as exc:
        if isinstance(exc, HTTPError):
            status = exc.code
            exc.close()
            message = f'Scanner returned HTTP {status}'
            code = 'invalid_query' if status == 400 else 'service_unavailable'
        elif isinstance(exc, QueryError):
            code, message = 'invalid_query', str(exc)
        elif isinstance(exc, ValueError):
            code, message = 'invalid_snapshot', 'Invalid or incompatible scanner response'
        else:
            code, message = 'source_unavailable', 'Cannot read the specified scanner service or saved report'
        result = {'schema_version': VERSION, 'error': {'code': code, 'message': message}}
        if args.get('json'):
            print(json.dumps(result))
        else:
            print(message, file=sys.stderr)
        return 2 if code == 'invalid_query' else 1
    if args.get('json'):
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        _print(result)
    return 3 if args.get('require_fresh') and result['stale'] else 0


if __name__ == '__main__':
    raise SystemExit(main())

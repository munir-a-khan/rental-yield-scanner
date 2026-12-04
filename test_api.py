import contextlib
import http.client
import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import cli
import report
import scanner_api as api
import service


NOW = 1_800_000_000


def fixture():
    offer = {'id': '10', 'gpu': 'RTX 4090', 'coin': 'PRL', 'provider': 'Vast.ai', 'state': 'positive',
             'kind': 'on-demand', 'profit_hour': .02, 'cost_coin': .43, 'sale_coin': .62,
             'rental_observed_at': NOW - 2, 'cash_timing': '2.3 PRL in 6 h · below pool payout', 'sample_secret': 'sensitive'}
    unknown = dict(offer, id='12', coin='QTC', state='unknown', reason='provider exception sensitive',
                   cash_timing='Sensitive private path', profit_hour=None)
    window = {'id': '10', 'gpu': 'RTX 4090', 'coin': 'PRL', 'kind': 'on-demand', 'start': NOW - 120,
              'last': NOW - 60, 'end': None, 'seconds': 60, 'samples': 2, 'peak_profit': .03, 'reason': 'open'}
    return {'now': NOW, 'interval': 60, 'rows': [offer, dict(offer, id='11'), unknown], 'windows': [window],
            'status': ['PRL: failed upstream URL containing sensitive credentials'], 'window_count': 800,
            'open_count': 1, 'closed_count': 799, 'polls': 5, 'market_info': {'PRL': {'pool_time': NOW - 5,
            'book_time': NOW - 1, 'bids': [[2, 123]], 'settlement': {'payout_default': 1, 'order_min_quote': .5,
            'order_min_coins': 1, 'quote_currency': 'USD'}, 'secret': 'sensitive'}}}


class APITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'dashboard.html'
        self.snapshot = fixture()

    def test_index_reads_same_payload_and_admits_legacy_and_json(self):
        self.snapshot['coverage'] = ['Unicode → plus </script> & markup']
        report.write_report(self.path, self.snapshot)
        raw = self.path.read_bytes()
        self.assertEqual(api.read_snapshot(self.path), self.snapshot)
        self.assertEqual(raw.count(api.SCRIPT_TAG), 1)
        self.path.write_bytes(raw[:-api.FOOTER_SIZE])
        self.assertEqual(api.read_snapshot(self.path), self.snapshot)
        self.path.write_text(json.dumps(self.snapshot))
        self.assertEqual(api.read_snapshot(self.path), self.snapshot)

    def test_broken_index_or_symlink_fails_instead_of_using_older_content(self):
        report.write_report(self.path, self.snapshot)
        raw = self.path.read_bytes()
        self.path.write_bytes(raw[:-api.FOOTER_SIZE] + api.FOOTER % (len(raw) + 80, 10))
        with self.assertRaises(api.SnapshotError):
            api.read_snapshot(self.path)
        symlink = self.path.parent / 'elsewhere'
        symlink.symlink_to(self.path)
        with self.assertRaises(OSError):
            api.read_snapshot(symlink)

    def test_cache_reopens_after_atomic_replacement(self):
        report.write_report(self.path, self.snapshot)
        cache = api.SnapshotCache(self.path)
        self.assertIs(cache.read(), cache.read())
        update = dict(self.snapshot, now=NOW + 60)
        report.write_report(self.path, update)
        self.assertEqual(cache.read()['now'], NOW + 60)

    def test_freshness_and_source_errors_independent_of_prices(self):
        status = api.query_snapshot(self.snapshot, now=NOW)
        self.assertTrue(status['degraded'])
        self.assertFalse(status['stale'])
        self.assertEqual(status['state_counts'], {'unknown': 1, 'positive': 2, 'flat': 0, 'negative': 0})
        self.assertEqual(status['source_errors'], ['PRL'])
        self.assertEqual((status['available_windows'], status['window_count']), (1,800))
        self.assertEqual(status['markets'][0]['quote_currency'], 'USD')
        self.assertEqual(status['markets'][0]['order_min_quote'], .5)
        self.assertNotIn('sensitive', json.dumps(status))
        self.assertTrue(api.query_snapshot(self.snapshot, now=NOW + 166)['stale'])
        self.assertTrue(api.query_snapshot(self.snapshot, now=NOW - 6)['stale'])
        self.assertFalse(api.query_snapshot(self.snapshot, now=NOW + 165)['stale'])

    def test_filtered_paging_and_allowlisted_items(self):
        first = api.query_snapshot(self.snapshot, 'offers', {'coin':'PRL','state':'positive','limit':'1'}, now=NOW)
        self.assertEqual((first['count'], first['total'], first['has_more']), (1,2,True))
        self.assertEqual(first['items'][0]['rental_observed_at'], NOW - 2)
        self.assertIn('below pool payout', first['items'][0]['cash_timing'])
        next_page = api.query_snapshot(self.snapshot, 'offers', {'offset':'1','limit':'1'}, now=NOW)
        self.assertEqual(next_page['items'][0]['id'], '11')
        unknown = api.query_snapshot(self.snapshot, 'offers', {'state':'unknown'}, now=NOW)['items'][0]
        self.assertIsNone(unknown['profit_hour'])
        self.assertIsNone(unknown['cash_timing'])
        self.assertNotIn('sensitive', json.dumps(first) + json.dumps(unknown))
        windows = api.query_snapshot(self.snapshot, 'windows', {'state':'open'},now=NOW)
        self.assertEqual(windows['items'][0]['seconds'], 60)
        self.assertIsNone(windows['items'][0]['end'])
        self.assertIsNone(windows['items'][0]['reason'])
        self.snapshot['windows'][0].update(end=NOW, reason='left_results_unconfirmed')
        closed = api.query_snapshot(self.snapshot, 'windows', {'state':'closed'}, now=NOW)
        self.assertEqual(closed['items'][0]['reason'], 'left_results_unconfirmed')

    def test_parameter_validation(self):
        for text in ('limit=1&limit=1', 'coin', 'x=%FF'):
            with self.subTest(text=text), self.assertRaises(api.QueryError):
                api.parse_query(text)
        queries = [('offers',{'limit':0}), ('windows',{'state':'positive'}), ('status',{'coin':'PRL'}),
                   ('offers',{'gpu':'RTX fake'}), ('offers',{'offset':-1}), ('windows',{'limit':101}),
                   ('offers',{'unknown':1}), ('offers',{'kind':'bid'})]
        for resource, params in queries:
            with self.subTest(params=params), self.assertRaises(api.QueryError):
                api.query_snapshot(self.snapshot, resource, params, now=NOW)

    def test_saved_cli_json_table_and_exit_codes(self):
        report.write_report(self.path, self.snapshot)
        args = ['--snapshot', str(self.path), 'offers', '--coin', 'PRL', '--limit','1','--json','--require-fresh']
        output = io.StringIO()
        with patch('scanner_api.time.time', return_value=NOW+300), contextlib.redirect_stdout(output):
            self.assertEqual(cli.main(args), 3)
        self.assertTrue(json.loads(output.getvalue())['stale'])
        table = io.StringIO()
        with contextlib.redirect_stdout(table):
            self.assertEqual(cli.main(['windows','--snapshot',str(self.path)]), 0)
        self.assertIn('Peak USD/h', table.getvalue())

    def test_service_http_and_cli_use_identical_data(self):
        config = Path(self.temp.name) / 'settings.json'
        config.write_text('{"interval":60}')
        server = service.make_server(('127.0.0.1', 0), self.path, config)
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        def stop():
            server.shutdown()
            server.server_close()
            thread.join()
        self.addCleanup(stop)
        def get(path, method='GET'):
            conn = http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
            try:
                conn.request(method,path)
                reply=conn.getresponse()
                return reply.status,reply.getheader('Content-Type'),reply.read()
            finally:
                conn.close()
        self.assertEqual(get('/api/v1/status')[0],503)
        self.assertEqual(get('/api/v1/status?coin=PRL')[0],400)
        with patch.object(service,'APP_DIR',Path(self.temp.name)):
            (Path(self.temp.name)/'openapi.json').write_text('{"openapi":"3.1.0"}')
            status, content, body = get('/api/v1/openapi.json')
            self.assertEqual((status,json.loads(body)['openapi']), (200,'3.1.0'))
            self.assertEqual(get('/api/v1/openapi.json','HEAD')[2],b'')
        report.write_report(self.path,self.snapshot)
        status, content, body = get('/api/v1/offers?coin=PRL&state=positive&limit=1')
        self.assertEqual(status,200)
        self.assertIn('application/json',content)
        self.assertEqual(json.loads(body)['items'][0]['id'],'10')
        self.assertEqual(get('/api/v1/windows','HEAD')[2],b'')
        self.assertEqual(get('/api/v2/status')[0],404)
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(cli.main(['status','--url',f'http://127.0.0.1:{server.server_port}','--json']),0)
        self.assertEqual(json.loads(output.getvalue())['offer_count'],3)


if __name__ == '__main__':
    unittest.main()

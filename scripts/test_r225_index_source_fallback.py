"""Official November OHLC table transcribed from TWSE HTML; JSON transport is mocked.
https://www.twse.com.tw/indicesReport/MI_5MINS_HIST?date=20261110&response=html
Retrieved 2026-11-30; this is test data, never a production backfill.
"""
import datetime as dt
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import update_taiex_daily as src

DAY=dt.date(2026,11,27)
MONTH=DAY.replace(day=1)
ROWS=[
['115/11/02',45034.53,45156.17,44399.10,44920.14],
['115/11/03',44481.59,44614.64,43191.58,43307.54],
['115/11/04',43449.45,43741.54,41855.82,42948.91],
['115/11/05',42666.13,42873.81,41513.57,41574.72],
['115/11/06',38915.76,40435.83,37837.05,39701.64],
['115/11/09',40347.28,42349.36,40347.28,41661.70],
['115/11/10',42130.33,43135.92,41930.03,42711.92],
['115/11/11',43135.76,44257.15,42708.05,44257.15],
['115/11/12',44180.46,44525.24,42943.50,43091.87],
['115/11/13',43719.75,44489.48,43534.12,43675.12],
['115/11/16',43512.42,43512.42,41040.08,41040.08],
['115/11/17',40546.64,41533.84,39786.45,40092.11],
['115/11/18',40720.09,40938.20,39260.99,40194.91],
['115/11/19',40145.73,40315.53,38259.70,38426.89],
['115/11/20',37646.13,37646.13,35738.68,36033.29],
['115/11/23',35899.48,37108.20,35442.41,36811.89],
['115/11/24',39148.91,40180.38,39148.91,40122.35],
['115/11/25',39983.91,39983.91,36681.90,38195.43],
['115/11/26',38435.99,39459.95,38435.99,39151.81],
['115/11/27',39168.57,39495.41,38890.53,39308.08],
]

def payload(rows): return io.BytesIO(json.dumps({'data':rows}).encode())

class IndexSourceFallback(unittest.TestCase):
    def test_wrong_month_switches_root(self):
        with patch.object(src,'urlopen',side_effect=[payload([['115/10/30',100,102,99,101]]),payload([['115/10/30',100,102,99,101]]),payload(ROWS)]) as f,patch.object(src.time,'sleep'):
            self.assertEqual(src.monthly(MONTH,src.INDEX_PATHS[0]),ROWS)
            self.assertEqual(f.call_count,3)
            self.assertTrue(f.call_args.args[0].full_url.startswith(src.BACKUP+src.INDEX_PATHS[0]))
    def test_invalid_ohlc_switches_route(self):
        def response(req,timeout):
            return payload(ROWS if src.INDEX_PATHS[1] in req.full_url else [['115/11/27',100,99,98,101]])
        with patch.object(src,'urlopen',side_effect=response),patch.object(src.time,'sleep'):
            self.assertEqual(src.monthly(MONTH,src.INDEX_PATHS[0]),ROWS)
            self.assertEqual(src.monthly.last_index_path,src.INDEX_PATHS[1])
    def test_bad_envelope_fallback(self):
        with patch.object(src,'urlopen',side_effect=[io.BytesIO(b'[]'),payload(ROWS)]),patch.object(src.time,'sleep'):
            self.assertEqual(src.monthly(MONTH,src.INDEX_PATHS[0]),ROWS)
    def test_all_wrong_month_fails(self):
        with patch.object(src,'urlopen',side_effect=lambda *a,**k:payload([['115/10/30',100,102,99,101]])),patch.object(src.time,'sleep'):
            with self.assertRaisesRegex(RuntimeError,'unavailable'):src.monthly(MONTH,src.INDEX_PATHS[0])
    def test_volume_month_fallback(self):
        rows=[['115/11/27','8,643,631,976','681,609,604,843','3,317,884','39,308.08','156.27']]
        with patch.object(src,'urlopen',side_effect=[payload([['115/10/30',1,1,1,1]]),payload(rows)]),patch.object(src.time,'sleep'):
            self.assertEqual(src.monthly(MONTH,'exchangeReport/FMTQIK'),rows)
    def test_official_table_overlap_and_new_bar(self):
        path=Path(__file__).resolve().parent/'taiex_20261126_overlap_fixture.json'
        actual=src.parse_month_ohlc(ROWS,MONTH)
        self.assertEqual(len(actual),20)
        self.assertEqual(actual['2026-11-27'],[39168.57,39495.41,38890.53,39308.08])
        # The original 11/26 comparison is a fixed regression, not a live data check.
        old=json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(old.get('asOf'),'2026-11-26')
        oldrows=src.verified_rows(old,DAY)
        overlap=sorted(set(oldrows)&set(actual))
        self.assertEqual(len(overlap),19)
        for d in overlap:self.assertEqual(oldrows[d][1:5],actual[d])
        incoming={d:[d,*v,None] for d,v in actual.items()}
        merged={**oldrows,**src.preserve_verified_overlap(oldrows,incoming)}
        self.assertEqual(len(merged),185)
        self.assertEqual([merged[d] for d in sorted(oldrows)],old['bars'])
        self.assertIsNone(merged['2026-11-27'][5])

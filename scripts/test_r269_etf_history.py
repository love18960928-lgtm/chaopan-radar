import copy, datetime as dt, unittest
from update_etf_daily import parse_month, month_starts, build_one
from backfill_etf_history_r269 import extend
from test_etf_daily import SAMPLE

TODAY=dt.date(2026,11,26)
ROW={'code':'00406A','latestDate':'2026-11-23','close':6.16,'bars':[['2026-11-23',5.77,6.2,5.70,6.16,1224087559]],'barCount':1,'distributionDetail':{'keep':True},'navDetail':{'date':'2026-11-23'}}
DOC={'schema':1,'kind':'etf-official-eod','asOf':'2026-11-23','rows':[ROW]}
class History(unittest.TestCase):
 def test_month_mismatch(self):
  with self.assertRaisesRegex(ValueError,'month mismatch'):parse_month(SAMPLE,'00406A','202610')
 def test_duplicate_date(self):
  d=copy.deepcopy(SAMPLE);d['data'].append(d['data'][0]);
  with self.assertRaisesRegex(ValueError,'duplicate'):parse_month(d,'00406A','202611')
 def test_offset(self):self.assertEqual(list(month_starts(TODAY,3,11)),['202512','202511','202510'])
 def test_extend_metadata(self):
  d=copy.deepcopy(DOC);r,n=extend(d,'00406A',1,0,TODAY,lambda _:SAMPLE,0)
  self.assertEqual(n,1);self.assertEqual(r['rows'][0]['barCount'],2);self.assertEqual(d,DOC);self.assertEqual(r['asOf'],DOC['asOf']);self.assertEqual({k:v for k,v in r['rows'][0].items() if k not in ('bars','barCount')},{k:v for k,v in ROW.items() if k not in ('bars','barCount')})
  self.assertEqual(extend(r,'00406A',1,0,TODAY,lambda _:SAMPLE,0)[1],0)
 def test_conflict(self):
  d=copy.deepcopy(DOC);d['rows'][0]['bars'][0][-1]+=1
  with self.assertRaisesRegex(ValueError,'overlap conflict'):extend(d,'00406A',1,0,TODAY,lambda _:SAMPLE,0)
 def test_failed_month_no_write(self):
  with self.assertRaisesRegex(ValueError,'incomplete'):extend(DOC,'00406A',2,0,TODAY,lambda _:SAMPLE,0)
 def test_newer_quotes_not_merged(self):
  d=copy.deepcopy(SAMPLE);d['data'].append(['115/11/24','1000','6000','6','6.2','5.9','6.1','-0.06','2']);r,n=extend(DOC,'00406A',1,0,TODAY,lambda _:d,0);self.assertEqual(r['asOf'],DOC['asOf']);self.assertEqual(r['rows'][0]['bars'][-1],ROW['bars'][-1]);self.assertEqual(n,1)
 def test_empty_no_change(self):self.assertEqual(extend(DOC,'00406A',1,1,TODAY,lambda _:{'stat':'沒有符合條件的資料','data':[]},0),(DOC,0))
 def test_invalid_offset(self):
  with self.assertRaises(ValueError):extend(DOC,'00406A',1,121,TODAY,lambda _:SAMPLE,0)

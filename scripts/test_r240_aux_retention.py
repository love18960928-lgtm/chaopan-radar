"""Supplemental retry: date integrity, optional-only payload, and partial recovery."""
import json, tempfile, unittest
from pathlib import Path
import market_intel_v311 as m
D='2026-12-02'; OLD='2026-12-01'
def feed(day=D):return {'asOf':day,'stocks':{},'indices':{},'institutional':{},'margin':{},'sources':{},'coverage':{}}
def margin(day):return {'date':day,'source':'TWSE MI_MARGN','marginLots':10,'marginPreviousLots':9,'marginDeltaLots':1,'shortLots':2,'shortPreviousLots':2,'shortDeltaLots':0}
class Retention(unittest.TestCase):
 def save(self, old, new):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'market-intel.json';p.write_text(json.dumps(old));ok=m.save(new,p);return ok,json.loads(p.read_text())
 def test_optional_margin_only(self):
  n=feed();n['marginMarket']={'date':D,'marginAmountYi':3};self.assertTrue(self.save(feed(),n)[0])
 def test_optional_derivatives_only(self):
  n=feed();n['derivatives']={'foreignTxOI':{'date':D,'netLots':3}};self.assertTrue(self.save(feed(),n)[0])
 def test_stale_rows_not_retained(self):
  o=feed();o['indices']['taiex']={'date':OLD,'close':100};o['institutional']['listed']={'date':OLD};o['stocks']['上市-2454']={'date':OLD};o['margin']['上市-2454']=margin(OLD);o['marginMarket']={'date':OLD};o['derivatives']={'foreignTxOI':{'date':OLD}}
  keys=['taiex','twse_bfi','twse_t86','twse_margin','twse_margin_total','taifex_foreign_tx'];o['sources']={k:{'status':'ok'} for k in keys};o['coverage']={k:1 for k in keys}
  n=feed();n['indices']['otc']={'date':D,'close':101};n['sources']={k:{'status':'error'} for k in keys};n['coverage']={k:0 for k in keys};ok,x=self.save(o,n);self.assertTrue(ok)
  self.assertNotIn('taiex',x['indices']);self.assertFalse(x['institutional']);self.assertFalse(x['stocks']);self.assertFalse(x['margin']);self.assertFalse(x.get('marginMarket'));self.assertFalse(x.get('derivatives'));self.assertTrue(all(x['sources'][k]['status']=='error' for k in keys));self.assertTrue(all(not x['coverage'][k] for k in keys))
 def test_good_same_day_preserved(self):
  o=feed();o['indices']['taiex']={'date':D,'close':100};o['stocks']['上市-2454']={'date':D,'foreignLots':1};o['margin']['上市-2454']=margin(D);o['sources']={k:{'status':'ok'} for k in ('taiex','twse_t86','twse_margin')}
  n=feed();n['indices']['otc']={'date':D,'close':101};n['sources']={k:{'status':'error'} for k in o['sources']};ok,x=self.save(o,n);self.assertTrue(ok);self.assertEqual(x['indices']['taiex']['close'],100);self.assertIn('上市-2454',x['stocks']);self.assertEqual(x['marginCoverage']['marginLotsSubtotal'],10);self.assertEqual(x['coverage']['twse_t86'],1)
 def test_new_data_wins(self):
  o=feed();o['indices']['taiex']={'date':D,'close':100};n=feed();n['indices']['taiex']={'date':D,'close':101};self.assertEqual(self.save(o,n)[1]['indices']['taiex']['close'],101)
 def test_vix_own_date_preserved_but_old_rejected(self):
  for date,expect in [(OLD,True),('2026-11-20',False),('2026-12-03',False)]:
   o=feed();o['indices']['usVix']={'date':date,'close':25};n=feed();n['indices']['otc']={'date':D,'close':101};self.assertEqual('usVix' in self.save(o,n)[1]['indices'],expect)
 def test_bad_margin_arithmetic_not_retained(self):
  o=feed();o['margin']['上市-2454']=dict(margin(D),marginDeltaLots=999);o['sources']['twse_margin']={'status':'ok'};n=feed();n['indices']['otc']={'date':D,'close':101};self.assertFalse(self.save(o,n)[1]['margin'])
 def test_older_snapshot_refused(self):
  n=feed(OLD);n['indices']['taiex']={'date':OLD,'close':100};self.assertFalse(self.save(feed(),n)[0])
 def test_all_empty_refused(self):self.assertFalse(self.save(feed(),feed())[0])
if __name__=='__main__':unittest.main()

import unittest
from update_otc_r322 import parse, merge, num, parse_history, backfill
import datetime as dt
class TestOTC(unittest.TestCase):
 def test_preserve_volume(self):
  self.assertEqual(merge([['2026-12-09',10,12,9,11,500]], [['2026-12-09',10,13,9,12,None]])[0][-1],500)
 def test_new_missing(self):
  self.assertIsNone(merge([], [['2026-12-09',10,12,9,11,None]])[0][-1])
 def test_bad_stored(self):
  with self.assertRaises(ValueError): merge([['2026-12-09',10,8,9,11,None]],[])
 def test_duplicate(self):
  b=['2026-12-09',10,12,9,11,None]
  with self.assertRaises(ValueError): merge([b,b],[])
 def test_nonfinite(self):
  with self.assertRaises(ValueError): num('NaN')
 def test_parse(self):
  self.assertEqual(parse([dict(Date='115/12/09',Open='10',High='12',Low='9',Close='11')])[0][0],'2026-12-09')
 def test_empty(self):
  with self.assertRaises(ValueError): parse([])
 def test_history(self):
  obj={'tables':[{'fields':['日期','開盤指數','最高指數','最低指數','收盤指數'],'data':[['115/12/09','10','12','9','11']]}]}
  self.assertEqual(parse_history(obj,2026,12)[0][0],'2026-12-09')
  with self.assertRaises(ValueError): parse_history(obj,2026,11)
 def test_official_aliases(self):
  obj={"stat":"ok","fields":["資料日期","開市","最高價","最低價","收市","漲跌"],"data":[["115/12/09",10,12,9,11,1]]}
  self.assertEqual(parse_history(obj,2026,12)[0][4],11)
 def test_bad_status(self):
  with self.assertRaises(ValueError): parse_history({"stat":"error"},2026,12)
 def test_backfill(self):
  def loader(y,m): return [[f'{y}-{m:02d}-01',10,12,9,11,None]]
  self.assertEqual(len(backfill([],dt.date(2026,12,9),loader,3)),3)
if __name__=='__main__': unittest.main()

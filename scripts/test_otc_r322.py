import unittest
from update_otc_r322 import parse, merge, num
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
if __name__=='__main__': unittest.main()

import pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
class T(unittest.TestCase):
 def test_free(self):
  s=(ROOT/'scripts/collector.py').read_text(encoding='utf-8');self.assertIn('freeOnlyPolicy',s)
  t=''.join((ROOT/f).read_text(encoding='utf-8',errors='ignore') for f in ['index.html','app-detail-swipe-v222.js','scripts/collector.py'])
  self.assertNotIn('api.fugle.tw',t);self.assertNotIn('getStockInfo',t)
if __name__=='__main__':unittest.main()

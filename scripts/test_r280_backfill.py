import datetime as dt
import unittest
from backfill_taiex_r279 import extend
class TestBackfill(unittest.TestCase):
    def setUp(self):
        self.today=dt.date(2026,12,9)
        bars=[[(dt.date(2026,10,26)+dt.timedelta(days=i)).isoformat(),10,12,9,11,None] for i in range(45)]
        self.old=dict(schema='chaopan-taiex-daily-v1',source='TWSE/TAIEX/MI_5MINS_HIST',bars=bars,asOf=bars[-1][0])
    def fetch(self,m,report):
        if 'FMTQIK' in report: return []
        return [[f'{m.year-1911}/{m.month:02}/{d:02}',10,12,9,11] for d in sorted({5, *[int(b[0][-2:]) for b in self.old['bars'] if b[0].startswith(m.strftime('%Y-%m'))]})]
    def test_newest(self):
        out=extend(self.old,self.today,self.fetch,batch=2,delay=0)
        self.assertEqual(out['r279VerifiedMonths'],['2026-10','2026-11'])
        self.assertEqual(len(out['bars']),46)
        self.assertEqual(out['asOf'],self.old['asOf'])
    def test_resume(self):
        out=extend(self.old,self.today,self.fetch,batch=2,delay=0)
        out=extend(out,self.today,self.fetch,batch=2,delay=0)
        self.assertEqual(len(out['bars']),48)
    def test_failure_rotation(self):
        def fail(m,r): raise ValueError('offline')
        out=extend(self.old,self.today,fail,batch=2,delay=0)
        self.assertEqual(out['bars'],self.old['bars'])
        out=extend(out,self.today,self.fetch,batch=2,delay=0)
        self.assertEqual(out['r279VerifiedMonths'],['2026-08','2026-09'])
        self.assertIn('2026-11',out['r279PendingMonths'])
if __name__=='__main__': unittest.main()

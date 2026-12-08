import datetime as dt
import unittest
from build_stock_history_r271 import payload
class ExtendedHistory(unittest.TestCase):
    def test_limit_and_overlap(self):
        for n in (781,1200,1201,1500):
            bars=[]; d=dt.date(2018,1,1)
            while len(bars)<n:
                if d.weekday()<5: bars.append([str(d),100,101,99,100,1000])
                d+=dt.timedelta(days=1)
            s={'code':'2454','market':'上市','bars':bars}
            r={**s,'date':bars[-1][0],'close':100,'bars':bars[-260:]}
            p=payload(r,s,r['date'])
            self.assertEqual(p['bars'],bars[-1200:])
            self.assertEqual(p['bars'][-260:],r['bars'])

import copy, datetime as dt, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import market_intel_v311 as m

DAY='2026-12-02'
ROOT=Path(__file__).resolve().parents[1]

def daily():
    d=dt.date.fromisoformat(DAY); days=[]
    while len(days)<50:
        if d.weekday()<5: days.append(d.isoformat())
        d-=dt.timedelta(days=1)
    bars=[[x,100,102,98,100,None] for x in reversed(days)]
    bars[-1]=[DAY,100,102,98,99,None]
    return {'schema':'chaopan-taiex-daily-v1','source':'TWSE/TAIEX/MI_5MINS_HIST','asOf':DAY,'bars':bars}

class Fallback(unittest.TestCase):
    def apply(self,raw,day=DAY,existing=None):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'index.json';p.write_text(json.dumps(raw))
            out={'asOf':day,'indices':{},'sources':{'taiex':{'status':'error'}},'coverage':{}}
            if existing:out['indices']['taiex']=existing
            return m.supplement_taiex_from_daily(out,p),out
    def test_exact_day(self):
        ok,o=self.apply(daily());self.assertTrue(ok);self.assertEqual(o['indices']['taiex']['pct'],-1);self.assertEqual(o['sources']['taiex_primary']['status'],'error')
    def test_stale_rejected(self):
        self.assertFalse(self.apply(daily(),'2026-12-03')[0])
    def test_exact_older_date(self):
        ok,o=self.apply(daily(),'2026-12-01');self.assertTrue(ok);self.assertEqual(o['indices']['taiex']['close'],100)
    def test_invalid_ohlc(self):
        x=daily();x['bars'][-1][2]=97;self.assertFalse(self.apply(x)[0])
    def test_wrong_source(self):
        x=daily();x['source']='unknown';self.assertFalse(self.apply(x)[0])
    def test_duplicate_day(self):
        x=daily();x['bars'][-2][0]=DAY;self.assertFalse(self.apply(x)[0])
    def test_invalid_asof(self):
        x=daily();x['asOf']='2026-12-01';self.assertFalse(self.apply(x)[0])
    def test_primary_kept(self):
        x={'close':101};ok,o=self.apply(daily(),existing=x);self.assertFalse(ok);self.assertEqual(o['indices']['taiex'],x)
    def test_bfi_dated_title(self):
        x={'title':'115年12月02日 三大法人買賣金額統計表','fields':['單位名稱','買賣差額'],'data':[['外資及陸資',100000000],['投信',200000000],['自營商(自行買賣)',300000000],['自營商(避險)',-100000000]]}
        self.assertEqual(m.twse_bfi(x,DAY)['dealer'],2);self.assertIsNone(m.twse_bfi(x,'2026-12-01'))

class Workflow(unittest.TestCase):
    def step(self, day=DAY, mismatch=False, hour=16):
        w=(ROOT/'.github/workflows/market-intel-retry-r238.yml').read_text();code=w.split("<<'PYDAY'\n")[1].split('\n          PYDAY',1)[0];code='\n'.join(x[10:] for x in code.splitlines());code=code.replace('now=dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))',f'now=dt.datetime(2026,12,2,{hour},0,tzinfo=dt.timezone(dt.timedelta(hours=8)))')
        old=os.getcwd()
        with tempfile.TemporaryDirectory() as t:
            try:
                os.chdir(t);Path('data').mkdir();r={'asOf':day,'mode':'live','marketAsOf':{'上市':day,'上櫃':day}};u=copy.deepcopy(r)
                if mismatch:u['marketAsOf']['上櫃']='2026-12-01'
                for n,x in [('radar',r),('universe',u)]:Path('data',n+'.json').write_text(json.dumps(x))
                exec(compile(code,'workflow','exec'),{})
            finally:os.chdir(old)
    def test_valid_session(self):self.step()
    def test_mismatch(self):
        with self.assertRaises(SystemExit):self.step(mismatch=True)
    def test_before_cutoff(self):
        with self.assertRaises(SystemExit):self.step(hour=8)
    def test_prior_session_morning(self):self.step(day='2026-12-01',hour=8)

if __name__=='__main__':unittest.main()

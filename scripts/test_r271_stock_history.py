import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from build_stock_history_r271 import payload,build

def sample():
    bars=[[str(dt.date(2024,1,1)+dt.timedelta(days=i)),100,101,99,100,1000.4] for i in range(300)]
    s={'code':'2454','market':'上市','bars':bars}
    r={'code':'2454','market':'上市','date':bars[-1][0],'close':100,'bars':[b[:5]+[1000] for b in bars[-260:]]}
    return r,s,r['date']
class History(unittest.TestCase):
    def test_correct_rounded_overlap(self):
        r,s,d=sample();p=payload(r,s,d);self.assertEqual(len(p['bars']),300);self.assertEqual(p['bars'][-260:],r['bars']);self.assertEqual(p['volumeUnit'],'lots')
    def test_r385_exact_decimal_lots(self):
        r,s,d=sample();r['volumePrecision']='decimalLots';r['bars']=s['bars'][-260:];p=payload(r,s,d)
        self.assertEqual(p['volumePrecision'],'decimalLots');self.assertEqual(p['bars'][-1][5],1000.4)
        r['bars']=[b[:5]+[1000] for b in r['bars']]
        with self.assertRaisesRegex(ValueError,'overlap'):payload(r,s,d)
    def test_no_extra(self):
        r,s,d=sample();s['bars']=s['bars'][-260:];self.assertIsNone(payload(r,s,d))
    def test_conflict(self):
        r,s,d=sample();s['bars'][-4][5]=2000
        with self.assertRaisesRegex(ValueError,'overlap'):payload(r,s,d)
    def test_future_and_duplicate(self):
        r,s,d=sample();s['bars'][-1][0]='2099-01-01'
        with self.assertRaises(ValueError):payload(r,s,d)
        r,s,d=sample();s['bars'][2]=s['bars'][1]
        with self.assertRaises(ValueError):payload(r,s,d)
    def test_wrong_stock(self):
        r,s,d=sample();s['code']='2330'
        with self.assertRaises(ValueError):payload(r,s,d)
    def test_invalid_candle(self):
        r,s,d=sample();s['bars'][0][2]=90
        with self.assertRaises(ValueError):payload(r,s,d)
    def test_build_removes_stale_and_keeps_inputs(self):
        r,s,d=sample()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data/stock-history').mkdir(parents=True);(root/'storage').mkdir()
            rows=[];stocks=[]
            for i in range(500):
                rows.append({**r,'code':str(1000+i)});stocks.append({**s,'code':str(1000+i)})
            stocks[0]={**stocks[0],'bars':stocks[0]['bars'][-260:]};stocks[1]={**stocks[1],'bars':[]}
            u=root/'data/universe.json';h=root/'storage/history.json';u.write_text(json.dumps({'asOf':d,'marketAsOf':{'上市':d,'上櫃':d},'coverage':500,'rows':rows}));h.write_text(json.dumps({'stocks':stocks}));before=u.read_bytes(),h.read_bytes();stale=root/'data/stock-history/twse-9999.json';stale.write_text('{}')
            rep=build(root);self.assertEqual((rep['published'],rep['no_extra'],rep['rejected']),(498,1,1));self.assertFalse(stale.exists());self.assertEqual(before,(u.read_bytes(),h.read_bytes()));self.assertEqual(build(root),rep)
    def test_wrong_market_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'data').mkdir();(root/'storage').mkdir();(root/'data/universe.json').write_text('{"asOf":"2026-11-26"}');(root/'storage/history.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'session'):build(root)
if __name__=='__main__':unittest.main()

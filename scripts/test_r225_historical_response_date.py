import copy
import unittest
from unittest.mock import patch
import collector as c

DAY='2026-11-27'
TW={'stat':'OK','date':'20261127','tables':[{'title':'115年11月27日 每日收盤行情','fields':['證券代號','證券名稱','成交股數','開盤價','最高價','最低價','收盤價'],'data':[['2330','台積電','12000000','100','110','98','106']]}]}
OT={'date':'115/11/27','tables':[{'fields':['代號','名稱','收盤','開盤','最高','最低','成交股數'],'data':[['6488','環球晶','510','498','512','494','3250000']]}]}
OLD={'reportDate':'115/11/27','aaData':[['6488','環球晶','500','+5','495','502','494','2500000']]}

class HistoricalResponseDate(unittest.TestCase):
    def test_valid_twse(self): self.assertEqual(c.parse_twse_rwd(TW,DAY)['2330']['bar'][0],DAY)
    def test_valid_modern(self): self.assertIn('6488',c.parse_otc_modern(OT,DAY))
    def test_valid_legacy(self): self.assertIn('6488',c.parse_otc_historical(OLD,DAY))
    def test_wrong_day_all_routes(self):
        for p,doc in [(c.parse_twse_rwd,TW),(c.parse_otc_modern,OT),(c.parse_otc_historical,OLD)]:
            with self.subTest(parser=p.__name__): self.assertEqual(p(doc,'2026-11-26'),{})
    def test_missing_date_all_routes(self):
        for p,doc in [(c.parse_twse_rwd,TW),(c.parse_otc_modern,OT),(c.parse_otc_historical,OLD)]:
            v=copy.deepcopy(doc);v.pop('date',None);v.pop('reportDate',None)
            for t in v.get('tables',[]):t.pop('title',None)
            with self.subTest(parser=p.__name__):self.assertEqual(p(v,DAY),{})
    def test_title_only(self):
        v=copy.deepcopy(TW);v.pop('date');self.assertIn('2330',c.parse_twse_rwd(v,DAY))
    def test_title_conflict(self):
        v=copy.deepcopy(TW);v['tables'][0]['title']='115年11月26日 每日收盤行情';self.assertEqual(c.parse_twse_rwd(v,DAY),{})
    def test_multiple_date_conflict(self):
        v={**OLD,'date':'2026-11-26'};self.assertEqual(c.parse_otc_historical(v,DAY),{})
    def test_invalid_date(self):
        self.assertEqual(c.parse_otc_modern({**OT,'date':'115/11/31'},DAY),{})
    def test_non_object(self):self.assertEqual(c.parse_twse_rwd([],DAY),{})
    def test_wrong_day_fallback_twse(self):
        latest=[{'Date':'1151127','Code':'2330','Name':'台積電','OpeningPrice':'100','HighestPrice':'110','LowestPrice':'98','ClosingPrice':'106','TradeVolume':'12000000'}]
        with patch.object(c,'get_json',side_effect=[{**TW,'date':'20261126'},latest]):
            self.assertIn('2330',c.fetch_market(DAY,'上市',True,1))
    def test_wrong_day_fallback_otc(self):
        with patch.object(c,'get_json',side_effect=[{**OT,'date':'115/11/26'},OLD]):
            self.assertIn('6488',c.fetch_market(DAY,'上櫃',False,1))

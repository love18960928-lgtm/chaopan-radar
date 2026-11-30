import unittest
from unittest.mock import patch
from urllib.parse import urlparse,parse_qs
import collector as c

DAY='2026-11-26'
# Transcribed one row from TPEx official HTML report 115/11/26; JSON envelope is simulated.
ROW=['5201','凱衛','26.30','+0.50','25.80','26.45','25.80','42,000','1,088,600','22','26.30','12','26.50','1','38,674,600','28.90','23.70']
FIELDS=['代號','名稱','收盤','漲跌','開盤','最高','最低','成交股數','成交金額(元)','成交筆數','最後買價','最後買量(張數)','最後賣價','最後賣量(張數)','發行股數','次日漲停價','次日跌停價']

def legacy(row=ROW, **kwargs):
    return {'reportDate':'115/11/26','aaData':[row],**kwargs}

class OTCReportColumns(unittest.TestCase):
    def test_official_layout_limit(self):
        self.assertEqual(c.parse_otc_historical(legacy(),DAY)['5201']['bar'],[DAY,25.8,26.45,25.8,26.3,42.,28.9])
    def test_ask_size_not_limit(self):
        row=ROW.copy();row[13]='900';self.assertEqual(c.parse_otc_historical(legacy(row),DAY)['5201']['bar'][-1],28.9)
    def test_truncated_no_limit(self):
        for n in (8,14,15,16,18):
            row=(ROW+['extra'])[:n];self.assertIsNone(c.parse_otc_historical(legacy(row),DAY)['5201']['bar'][-1])
    def test_header_reordered(self):
        self.assertEqual(c.parse_otc_historical(legacy(ROW[::-1],fields=FIELDS[::-1]),DAY)['5201']['bar'][-1],28.9)
    def test_header_without_limit(self):
        self.assertIsNone(c.parse_otc_historical(legacy(ROW[:14],fields=FIELDS[:14]),DAY)['5201']['bar'][-1])
    def test_header_wrong_date(self):
        self.assertEqual(c.parse_otc_historical(legacy(fields=FIELDS),'2026-11-27'),{})
    def test_bad_optional_limit(self):
        for bad in ['NaN','Infinity','0','-1','--']:
            row=ROW.copy();row[15]=bad;self.assertIsNone(c.parse_otc_historical(legacy(row),DAY)['5201']['bar'][-1])
    def test_modern_route(self):
        payload={'date':'115/11/26','tables':[{'fields':FIELDS,'data':[ROW]}]}
        with patch.object(c,'get_json',return_value=payload) as f:
            self.assertIn('5201',c.fetch_market(DAY,'上櫃',False,1))
            u=urlparse(f.call_args.args[0]);self.assertTrue(u.path.endswith('/afterTrading/otc'));self.assertEqual(parse_qs(u.query)['date'],['2026/11/26']);self.assertEqual(parse_qs(u.query)['type'],['EW'])
    def test_wrong_date_modern_falls_back(self):
        with patch.object(c,'get_json',side_effect=[{'date':'115/11/25','tables':[{'fields':FIELDS,'data':[ROW]}]},legacy()]):
            self.assertEqual(c.fetch_market(DAY,'上櫃',False,1)['5201']['bar'][-1],28.9)

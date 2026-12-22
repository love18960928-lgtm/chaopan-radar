import unittest, datetime
from performance import calendar_diary
from update_institutions import parse_t86,T86Unavailable
from update_etf_daily import build_one

class Integrity(unittest.TestCase):
 def test_t86(self):
  d='2026-12-21'
  p=dict(stat='OK',fields=['證券代號','外陸資買賣超股數','投信買賣超股數','自營商買賣超股數'],data=[[str(i),1,2,3] for i in range(1100,1600)])
  with self.assertRaises(T86Unavailable):parse_t86(p,d)
  with self.assertRaises(T86Unavailable):parse_t86(dict(p,date='20261218'),d)
  p['date']='20261221'
  self.assertEqual(len(parse_t86(p,d)),500)
  with self.assertRaises(T86Unavailable):parse_t86(dict(p,title='115年12月18日'),d)
  with self.assertRaises(T86Unavailable):parse_t86(dict(p,data=[[str(i),1,2,3] for i in range(110000,110500)]),d)
 def test_ex(self):
  data={'stat':'OK','fields':['日期','成交股數','開盤價','最高價','最低價','收盤價','漲跌價差'],'data':[['115/12/01',1000,10,10,10,10,'0'],['115/12/02',1000,9,9,9,9,'X0.00']]}
  row,_=build_one('00406A',1,datetime.date(2026,12,2),0,lambda _:data)
  self.assertIsNone(row['changePct'])
 def test_calendar(self):
  ds=['2026-12-'+str(i) for i in [14,15,16,17,18,21,22]]
  cal=dict(schema='chaopan-taiex-daily-v1',asOf=ds[-1],missingMonths=[],bars=[[d] for d in ds])
  r=dict(market='上市',code='1101',priceConfirmed=True,date=ds[0],close=100)
  bars=[[d,100,104,98,102,300] for d in ds]
  def run(old,day,stamp,b):
   return calendar_diary(old,{'上市1101':{'bars':b}},[r],day,stamp+'T08:00:00+00:00',cal)
  self.assertEqual(run([],ds[0],ds[1],bars)[1],[])
  old=run([],ds[0],ds[0],bars)[1]
  self.assertEqual(len(run(old,ds[0],ds[0],bars)[1]),1)
  x,y=run(old,ds[-1],ds[-1],bars)
  self.assertEqual(y[0]['return5Pct'],2)
  self.assertEqual(x['sample5'],1)
  self.assertEqual(run(y,ds[-1],ds[-1],bars[:2]+bars[3:])[1][0]['status5'],'missingSession')
  self.assertEqual(run(y,ds[-1],ds[-1],bars[:1]+bars[2:])[1][0]['status5'],'noEntry')
  self.assertIsNone(old[0]['publishedAt'])
 def test_cutoff(self):
  from collector import financial_date_ok
  self.assertFalse(financial_date_ok({'epsStatementDate':'2026-12-22'},'2026-12-21'))
  self.assertTrue(financial_date_ok({'epsStatementDate':'2026-12-21'},'2026-12-21'))
  self.assertFalse(financial_date_ok({'valuationDate':'2026-12-22'},'2026-12-21'))

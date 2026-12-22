import datetime as dt
import unittest
from research_integrity_r385 import parse_twse_actions, adjust_known_prices, canonical_pool, annotate_actions
from performance import calendar_diary, modeled_fixed_stop
from structure_v25 import _events_from_levels
from unittest.mock import patch
from continuation_v303 import continuation_context

class Integrity(unittest.TestCase):
    def test_reference_adjustment(self):
        # TWSE published 2026-12-22 ex-date previous/ref 62.40/60.99.
        payload={'stat':'OK','fields':['資料日期','股票代號','除權息前收盤價','除權息參考價','權/息'],
                 'data':[['115年12月22日','1727','62.40','60.99','權']]}
        actions=list(parse_twse_actions(payload,'2026-12-22').values())
        bars=[['2026-12-21',62.4,62.4,62.4,62.4,102],['2026-12-22',60.99,61,60,60.99,100]]
        adjusted,used=adjust_known_prices(bars,actions)
        self.assertAlmostEqual(adjusted[0][4],60.99)
        self.assertEqual(adjusted[0][5],102)
        self.assertEqual(bars[0][4],62.4)
        self.assertEqual(used,['2026-12-22'])
        with self.assertRaises(ValueError):parse_twse_actions(payload,'2026-12-21')
        cash=dict(payload,data=[['115年12月21日','1817','40.80','39.00','息']])
        a=parse_twse_actions(cash,'2026-12-21')['1817']
        self.assertEqual(a['referencePrice'],39.0)
        self.assertEqual(a['kind'],'息')
        bars[0][4]=63
        self.assertIsNone(adjust_known_prices(bars,actions)[0])
        row={'market':'上市','code':'1727','bars':bars,'priceConfirmed':True,'tags':['first']}
        annotate_actions([row],{'上市1727':{'knownCompanyActions':actions}},'2026-12-22')
        self.assertFalse(row['priceConfirmed'])
        self.assertTrue(row['possiblePriceAdjustment'])

    def test_pool_no_legacy_requirement(self):
        day='2026-12-22'
        s={'asOf':day,'candidates':[{'market':'上市','code':'1111','tags':['first']}]}
        rows=[dict(market='上市',code='1111',date=day,priceConfirmed=False,tags=[]),
              dict(market='上市',code='2222',date=day,priceConfirmed=True,tags=['first'],unifiedScore=85,lots=10)]
        self.assertEqual([r['code'] for r in canonical_pool(s,rows)],['2222'])
        self.assertEqual(s['candidateCount'],1)
        self.assertEqual(s['priorityTop60'][0]['code'],'2222')

    def test_future_cluster_does_not_certify(self):
        b=[[(dt.date(2026,1,1)+dt.timedelta(days=i)).isoformat(),10,11,9,10,100] for i in range(65)]
        b[60][4]=12
        b[-1][4]=12
        level={'price':11,'formedIndex':5,'date':b[5][0],'strength':4}
        with patch('structure_v25.unified_structure',return_value={'recentResistanceLevels':[]}):
            self.assertIsNone(_events_from_levels(b,{'recentResistanceLevels':[level]}))
        with patch('structure_v25.unified_structure',return_value={'recentResistanceLevels':[level]}):
            event=_events_from_levels(b,{'recentResistanceLevels':[level]})
            self.assertLess(event['levelKnownBy'],event['date'])

    def test_stop_gap_and_ambiguity(self):
        self.assertEqual(modeled_fixed_stop([['a',100,125,89,110,100]],90)['reason'],'stopFirst')
        self.assertAlmostEqual(modeled_fixed_stop([['a',100,105,95,100,100],['b',80,85,78,81,100]],90)['netReturnPct'],-20.785,places=2)
        self.assertEqual(modeled_fixed_stop([['a',100,100,100,100,100]],90)['status'],'lockedExitUnresolved')

    def test_missing_session_denominator_and_late_generation(self):
        dates=[(dt.date(2026,1,1)+dt.timedelta(days=i)).isoformat() for i in range(24)]
        bars=[[d,10,11,9,10.5,100] for d in dates]
        calendar={'schema':'chaopan-taiex-daily-v1','missingMonths':[],'asOf':dates[-1],'bars':bars}
        rows=[dict(date=dates[0],market='上市',code=c,close=10,priceConfirmed=True) for c in ('1111','2222')]
        stocks={'上市1111':{'bars':bars},'上市2222':{'bars':bars[:3]+bars[4:]}}
        version='r385-calendar-research'
        _,events=calendar_diary([],stocks,rows,dates[0],dates[0]+'T15:00:00+08:00',calendar,version)
        s,events=calendar_diary(events,stocks,[],dates[-1],dates[-1]+'T15:00:00+08:00',calendar,version)
        self.assertEqual(s['coverageAudit5']['mature'],2)
        self.assertEqual(s['coverageAudit5']['unresolved'],1)
        self.assertEqual(s['coverageAudit5']['netPositiveSignalRateBoundsPct'],[50,100])
        self.assertIsNone(s['netWinRate5'])
        self.assertFalse(s['publicationVerified'])
        _,late=calendar_diary([],stocks,rows,dates[0],dates[1]+'T09:00:00+08:00',calendar,version)
        self.assertEqual(late,[])

if __name__=='__main__':unittest.main()

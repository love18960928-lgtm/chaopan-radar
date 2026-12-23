"""R390 adversarial tests: bad reference sessions cannot advertise breakouts."""
import copy
import datetime as dt
import unittest
from session_gate_r390 import inspect_stock_sessions, gate_universe_sessions
from research_integrity_r385 import canonical_pool


def fixtures():
    days = [(dt.date(2026,1,1)+dt.timedelta(days=i)).isoformat() for i in range(130)]
    calendar = {'schema':'chaopan-taiex-daily-v1', 'asOf':days[-1],
                'missingMonths':[], 'bars':[[d] for d in days]}
    stock = {'market':'上市','code':'1101',
             'bars':[[d,100.,105.,95.,101.,120.] for d in days]}
    row = {'market':'上市','code':'1101','date':days[-1],
           'priceConfirmed':True,'preLaunch':True,'confirmed':True,
           'unifiedScore':80,'unifiedStage':'近期首次突破','opportunityScore':70,
           'tags':['first','near'],'riskLevel':'low','riskStatus':'突破後偏強',
           'structureV23':{'priceBreakout':True,'volumeBreakout':True}}
    return days,calendar,stock,row


class R390SessionGate(unittest.TestCase):
    def test_clean_reference_window_does_not_fake_full_coverage(self):
        days,cal,stock,row=fixtures()
        result=gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(result['blockedCount'],0)
        self.assertTrue(row['priceConfirmed'])
        self.assertFalse(result['independentSecuritiesMasterVerified'])
        self.assertFalse(result['corporateActionsVerified'])

    def test_one_missing_session_blocks_breakout_and_pool_but_not_chart(self):
        days,cal,stock,row=fixtures()
        stock['bars']=[b for b in stock['bars'] if b[0]!=days[-8]]
        original=copy.deepcopy(stock['bars'])
        out=gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(out['blockedCount'],1)
        self.assertEqual(row['sessionGateStatus'],'missingSessionsUnclassified')
        self.assertFalse(row['priceConfirmed'])
        self.assertFalse(row['preLaunch'])
        self.assertIsNone(row['unifiedScore'])
        self.assertEqual(row['riskLevel'],'unknown')
        self.assertIn('非空頭訊號',row['riskStatus'])
        self.assertEqual(stock['bars'],original) # source preserved
        snapshot={'asOf':days[-1], 'candidates':[]}
        self.assertEqual(canonical_pool(snapshot,[row]),[])
        self.assertEqual(snapshot['candidateCount'],0)

    def test_duplicate_date_cannot_be_collapsed_silently(self):
        days,cal,stock,row=fixtures()
        stock['bars'].append(stock['bars'][-3][:])
        report=gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(row['sessionGateStatus'],'duplicateOrUnorderedBar')
        self.assertEqual(report['examples'][0]['duplicateCount'],1)

    def test_out_of_order_quote_cannot_be_sorted_to_hide_fault(self):
        days,cal,stock,row=fixtures()
        stock['bars'][-2],stock['bars'][-3]=stock['bars'][-3],stock['bars'][-2]
        report=gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(row['sessionGateStatus'],'duplicateOrUnorderedBar')
        self.assertTrue(report['examples'][0]['outOfOrder'])

    def test_zero_volume_cannot_become_confirmed_breakout(self):
        days,cal,stock,row=fixtures()
        stock['bars'][-1][5]=0
        gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(row['sessionGateStatus'],'invalidOHLCV')
        self.assertEqual(row['structureV23']['priceBreakout'],False)
        self.assertEqual(row['tags'],[])

    def test_inverted_ohlc_is_not_bullish_or_bearish_signal(self):
        days,cal,stock,row=fixtures()
        stock['bars'][-11][2]=93 # high < low
        gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(row['sessionGateStatus'],'invalidOHLCV')
        self.assertEqual(row['riskLevel'],'unknown')

    def test_calendar_stale_fails_closed_not_interpreted_as_zero_breakouts(self):
        days,cal,stock,row=fixtures()
        cal['asOf']=days[-2]
        report=gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(row['sessionGateStatus'],'referenceCalendarUnverified')
        self.assertEqual(report['blockedCount'],1)

    def test_insufficient_calendar_warmup_is_not_contiguous_120(self):
        days,cal,stock,row=fixtures()
        cal['bars']=cal['bars'][-61:]
        result=gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(row['sessionGateStatus'],'referenceCalendarInsufficient')
        self.assertEqual(result['blockedCount'],1)

    def test_newly_listed_cannot_claim_120_session_evidence(self):
        days,cal,stock,row=fixtures()
        stock['bars']=stock['bars'][-90:]
        result=gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(result['blockedCount'],1)
        self.assertGreater(result['examples'][0]['missingCount'],0)
        self.assertEqual(row['sessionGateStatus'],'insufficientReferenceHistory')

    def test_unrelated_old_gap_outside_120_window_not_blocked(self):
        days,cal,stock,row=fixtures()
        stock['bars']=[b for b in stock['bars'] if b[0]!=days[1]]
        out=gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(out['blockedCount'],0)

    def test_future_price_bar_cannot_leak_into_asof_judgement(self):
        days,cal,stock,row=fixtures()
        stock['bars'].append(['2026-12-31',100.,105.,95.,103.,120.])
        report=gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(row['sessionGateStatus'],'futureBarDetected')
        self.assertEqual(report['examples'][0]['futureBarCount'],1)
        self.assertFalse(row['priceConfirmed'])

    def test_extra_non_index_bar_does_not_create_fake_trading_day(self):
        days,cal,stock,row=fixtures()
        # The calendar is synthetic: skip a day in the *reference index*, but
        # retain the stock quote for that date. This is not a proven session.
        cal['bars']=[b for b in cal['bars'] if b[0]!=days[-4]]
        report=gate_universe_sessions([row],{'上市1101':stock},cal,days[-1])
        self.assertEqual(row['sessionGateStatus'],'offCalendarBarDetected')
        self.assertEqual(report['examples'][0]['offCalendarBarCount'],1)

    def test_zero_rows_summary_safe(self):
        days,cal,_,_=fixtures()
        out=gate_universe_sessions([],{},cal,days[-1])
        self.assertEqual(out['stockRowsChecked'],0)
        self.assertEqual(out['blockedCount'],0)


if __name__=='__main__':
    unittest.main()

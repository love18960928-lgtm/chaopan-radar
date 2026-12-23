"""R388 adversarial tests: unknown data must never become proven P&L."""
import datetime as dt
import unittest
from unittest.mock import patch

from research_cohort_r387 import run_cohort
from replay_r387 import replay
from session_integrity_r388 import audit_session_continuity

V = 'r388-synthetic'


def fixture(n=26):
    days = [(dt.date(2026, 1, 1) + dt.timedelta(days=i)).isoformat() for i in range(n)]
    bars = [[d, 100., 105., 95., 101., 100.] for d in days]
    calendar = lambda i: dict(schema='chaopan-taiex-daily-v1', asOf=days[i], missingMonths=[],
                              bars=[[d] for d in days[:i+1]])
    row = dict(date=days[0], market='上市', code='1101', name='TEST', close=101., priceConfirmed=True,
               corporateActionCoverage='verifiedFullHistory', priceBasis='adjusted-ohlc', neck=98.)
    stocks = {'上市1101': dict(code='1101',market='上市', volumeUnit='lots', volumeUnitVerifiedFrom=days[0], bars=bars)}
    return days, bars, calendar, row, stocks


def run(events, seals, stocks, rows, day, cal, **opts):
    return run_cohort(events, seals, stocks, rows, day, day+'T15:00:00+08:00',
                      cal, version=V, quote_coverage_ok=opts.get('coverage', True))


class ForwardCohortAdversarial(unittest.TestCase):
    def test_unknown_coverage_by_default_stays_unverified(self):
        days, bars, cal, row, stocks = fixture()
        _, ev, seals = run_cohort([], {}, stocks, [row], days[0], days[0]+'T15:00:00+08:00',cal(0), V)
        report, ev, _ = run_cohort(ev, seals, stocks, [], days[7], days[7]+'T15:00:00+08:00',cal(7), V)
        self.assertEqual(report['sample5'], 0)
        self.assertEqual(ev[0]['status5'], 'securityMasterUnverified')

    def test_sealed_signal_deletion_detected_and_maturation_blocked(self):
        days, bars, cal, row, stocks = fixture()
        _, ev, seals = run([], {}, stocks, [row], days[0], cal(0))
        report, ev2, _ = run([], seals, stocks, [], days[7], cal(7))
        self.assertIn(days[0], report['sealedDayIntegrityViolations'])
        self.assertEqual(ev2, [])
        report, tampered, _ = run([{**ev[0], 'signalClose':999}], seals, stocks, [], days[7], cal(7))
        self.assertIn(days[0], report['sealedDayIntegrityViolations'])
        self.assertNotIn('5', tampered[0]['frozenOutcomes'])

    def test_tamper_after_maturity_excluded_from_conditional_statistics(self):
        days, bars, cal, row, stocks = fixture()
        _, ev, seals = run([], {}, stocks, [row], days[0], cal(0))
        _, matured, seals = run(ev, seals, stocks, [], days[7], cal(7))
        mutated = [{**matured[0], 'signalClose': 2000.}]
        report, events, _ = run(mutated, seals, stocks, [], days[9], cal(9))
        self.assertIn(days[0], report['sealedDayIntegrityViolations'])
        self.assertEqual(report['sample5'], 0)
        self.assertEqual(report['outcomes5']['sealIntegrityViolated'], 1)
        self.assertIsNotNone(events[0]['netReturn5Pct'])  # provenance retained but not counted

    def test_volume_verification_cannot_retroactively_certify_old_signal(self):
        days, bars, cal, row, stocks = fixture()
        stocks['上市1101']['volumeUnitVerifiedFrom'] = days[1]
        _, ev, seals = run([], {}, stocks, [row], days[0], cal(0))
        report, updated, _ = run(ev, seals, stocks, [], days[7], cal(7))
        self.assertEqual(report['sample5'], 0)
        self.assertEqual(updated[0]['status5'], 'volumeUnitUnverified')

    def test_frozen_outcome_only_does_not_trip_signal_digest(self):
        days, _, cal, row, stocks = fixture()
        _, ev, seals = run([], {}, stocks, [row], days[0], cal(0))
        report, matured, matured_seals = run(ev, seals, stocks, [], days[7], cal(7))
        self.assertEqual(report['sealedDayIntegrityViolations'], [])
        report2, _, _ = run(matured, matured_seals, stocks, [], days[9], cal(9))
        self.assertEqual(report2['sealedDayIntegrityViolations'], [])

    def test_volume_metadata_missing_blocks_return(self):
        days, _, cal, row, stocks = fixture()
        del stocks['上市1101']['volumeUnit']
        _, ev, seals = run([], {}, stocks, [row], days[0], cal(0))
        report, matured, _ = run(ev, seals, stocks, [], days[7], cal(7))
        self.assertEqual(report['sample5'],0)
        self.assertEqual(matured[0]['status5'],'volumeUnitUnverified')

    def test_wrong_volume_source_after_entry_blocks_return(self):
        days, _, cal, row, stocks = fixture()
        _, ev, seals = run([], {}, stocks, [row], days[0], cal(0))
        stocks['上市1101']['volumeUnit']='shares'
        _, matured, _ = run(ev, seals, stocks, [], days[7], cal(7))
        self.assertEqual(matured[0]['status5'],'volumeUnitUnverified')

    def test_invalid_ohlc_is_not_research_profit(self):
        days, bars, cal, row, stocks = fixture()
        _, ev, seals = run([], {}, stocks, [row], days[0], cal(0))
        corrupt = [b[:] for b in bars]
        corrupt[5][2] = 90.  # high below low/close
        stocks['上市1101']['bars'] = corrupt
        report, matured, _ = run(ev, seals, stocks, [], days[7], cal(7))
        self.assertEqual(report['sample5'],0)
        self.assertEqual(matured[0]['status5'], 'invalidOHLC')

    def test_seal_without_signals_has_digest(self):
        days, _, cal, _, stocks = fixture()
        report, events, seals = run([], {}, stocks, [], days[0], cal(0))
        self.assertEqual(seals[V][days[0]]['signalCount'], 0)
        self.assertEqual(len(seals[V][days[0]]['eventDigest']),64)
        self.assertEqual(report['sealedDayIntegrityViolations'],[])


class ReplayGapTests(unittest.TestCase):
    def setup_synthetic(self, missing=None):
        days=[(dt.date(2026, 1, 1)+dt.timedelta(days=i)).isoformat() for i in range(210)]
        bars=[[d, 100., 105., 95., 101., 100.] for i,d in enumerate(days) if i!=missing]
        history={'stocks':[dict(market='上市',code='1101',bars=bars)]}
        calendar=dict(schema='chaopan-taiex-daily-v1',missingMonths=[],asOf=days[-1],bars=[[d] for d in days])
        return history,calendar

    def breakout(self, prefix, **kwargs):
        return {'priceBreakout':True, 'cycle': {'eventDate':prefix[-1][0], 'levelKnownBy':prefix[-2][0]}}

    def test_valid_prefix_discovers_event(self):
        history,cal=self.setup_synthetic()
        with patch('replay_r387.cycle_judgement', self.breakout):
            report=replay(history,cal,trading_days=15,max_stocks=1)
        self.assertEqual(report['scans'],15)
        self.assertEqual(report['confirmedEvents'],15)
        self.assertFalse(report['oosValidated'])

    def test_unclassified_missing_day_excludes_later_events(self):
        history,cal=self.setup_synthetic(missing=120)
        with patch('replay_r387.cycle_judgement', self.breakout):
            report=replay(history,cal,trading_days=15,max_stocks=1)
        self.assertEqual(report['scans'],0)
        self.assertEqual(report['confirmedEvents'],0)
        self.assertEqual(report['excludedDueToUnclassified120SessionGaps'],15)

    def test_unknown_level_date_is_rejected(self):
        history,cal=self.setup_synthetic()
        def unknown(prefix, **kwargs):
            return {'priceBreakout':True,'cycle': {'eventDate':prefix[-1][0]}}
        with patch('replay_r387.cycle_judgement', unknown):
            report=replay(history,cal,trading_days=3,max_stocks=1)
        self.assertEqual(report['confirmedEvents'],0)
        self.assertEqual(len(report['timingViolations']),3)

    def test_unsorted_calendar_refused(self):
        history,cal=self.setup_synthetic()
        cal['bars'][10],cal['bars'][9]=cal['bars'][9],cal['bars'][10]
        with self.assertRaises(ValueError):
            replay(history,cal,trading_days=3,max_stocks=1)

    def test_missing_session_audit_has_no_fake_reason(self):
        history,cal=self.setup_synthetic(missing=120)
        s=history['stocks'][0]
        stock={'上市1101':s}
        report=audit_session_continuity(stock,cal,cal['asOf'],lookback=150)
        self.assertEqual(report['missingSessionCases'],1)
        self.assertEqual(report['stocksWithUnclassifiedGaps'],1)
        self.assertFalse(report['performanceEligible'])
        self.assertIn('unclassified', report['examples'][0]['reason'])

if __name__=='__main__':
    unittest.main()

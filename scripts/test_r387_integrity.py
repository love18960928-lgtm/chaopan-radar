import datetime as dt
import tempfile
import unittest
from pathlib import Path

from research_cohort_r387 import run_cohort, rules_fingerprint
from etf_quality_r387 import annotate

V = 'r387-test'


def fixture(n=25):
    dates = [(dt.date(2026, 1, 1) + dt.timedelta(days=i)).isoformat() for i in range(n)]
    bars = [[d, 100., 105., 95., 101., 100.] for d in dates]
    c = lambda i: dict(schema='chaopan-taiex-daily-v1', asOf=dates[i], missingMonths=[],
                       bars=[[d] for d in dates[:i+1]])
    r = dict(date=dates[0], market='上市', code='1101', name='TEST',
             close=101., priceConfirmed=True, corporateActionCoverage='verifiedFullHistory',
             priceBasis='adjusted-ohlc', neck=98.)
    stocks = {'上市1101': {'bars': bars, 'volumeUnit': 'lots', 'volumeUnitVerifiedFrom': dates[0]}}
    return dates, bars, c, r, stocks


def run(old, seals, stocks, rows, day, cal, *, allow=True):
    return run_cohort(old, seals, stocks, rows, day, day+'T15:00:00+08:00',
                      cal, version=V, quote_coverage_ok=allow)


class R387Cohort(unittest.TestCase):
    def test_zero_signal_sealed_then_cannot_backfill(self):
        dates, bars, cal, row, stocks = fixture()
        s, ev, seals = run([], {}, stocks, [], dates[0], cal(0))
        self.assertTrue(s['acceptedNewDaySeal'])
        self.assertEqual(s['sealedZeroSignalDays'], 1)
        self.assertEqual(ev, [])
        again, ev2, seals2 = run(ev, seals, stocks, [row], dates[0], cal(0))
        self.assertEqual(len(ev2), 0)
        self.assertEqual(again['rejectedSameDayLateSignals'], 1)
        self.assertEqual(seals2[V][dates[0]]['signalCount'], 0)

    def test_unchanged_seal_cannot_append_a_second_stock(self):
        dates, bars, cal, row, stocks = fixture()
        _, events, seals = run([], {}, stocks, [row], dates[0], cal(0))
        add = dict(row, code='2202')
        report, rerun, _ = run(events, seals, stocks, [row, add], dates[0], cal(0))
        self.assertEqual(len(rerun), 1)
        self.assertEqual(report['rejectedSameDayLateSignals'], 1)

    def test_coverage_90pct_creates_provisional_seal_but_no_performance(self):
        dates, _, cal, row, stocks = fixture()
        report, events, seals = run([], {}, stocks, [row], dates[0], cal(0), allow=False)
        self.assertTrue(report['acceptedNewDaySeal'])
        self.assertEqual(len(events), 1)
        self.assertFalse(report['quoteCoverageReady'])
        self.assertEqual(seals[V][dates[0]]['quoteCoverage'], 'unverified-provisional')
        report2, updated, _ = run(events, seals, stocks, [], dates[7], cal(7), allow=False)
        self.assertEqual(updated[0]['status5'], 'securityMasterUnverified')
        self.assertEqual(report2['sample5'], 0)
        self.assertIsNone(report2['netWinRate5'])

    def test_invalid_calendar_blocks_all_new_signals(self):
        dates, _, cal, row, stocks = fixture()
        bad = cal(0)
        bad['asOf'] = dates[1]
        report, events, _ = run([], {}, stocks, [row], dates[0], bad)
        self.assertFalse(report['calendarReady'])
        self.assertEqual(events, [])

    def test_naive_or_late_generated_time_not_accepted(self):
        dates, _, cal, row, stocks = fixture()
        for t in (dates[0]+'T15:00:00', dates[0]+'T13:59:00+08:00',
                  dates[1]+'T09:00:00+08:00'):
            _, events, _ = run_cohort([], {}, stocks, [row], dates[0], t, cal(0), V)
            self.assertEqual(events, [])

    def test_corporate_action_unverified_remains_in_denominator_but_not_return(self):
        dates, _, cal, row, stocks = fixture()
        row['corporateActionCoverage'] = 'unverified'
        _, ev, seals = run([], {}, stocks, [row], dates[0], cal(0))
        report, ev, _ = run(ev, seals, stocks, [], dates[7], cal(7))
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]['status5'], 'corporateActionUnverified')
        self.assertIsNone(ev[0]['netReturn5Pct'])
        self.assertEqual(report['outcomes5']['corporateActionUnverified'], 1)
        self.assertEqual(report['sample5'], 0)
        self.assertIsNone(report['netWinRate5'])

    def test_explicit_unresolved_action_not_counted_as_return(self):
        dates, _, cal, row, stocks = fixture()
        row['corporateActionStatus'] = 'unresolved'
        _, ev, seals = run([], {}, stocks, [row], dates[0], cal(0))
        _, ev, _ = run(ev, seals, stocks, [], dates[7], cal(7))
        self.assertEqual(ev[0]['status5'], 'corporateActionUnverified')
        self.assertEqual(ev[0]['actionAudit'], 'unresolved')

    def test_freeze_mature_returns_against_future_bar_correction(self):
        dates, bars, cal, row, stocks = fixture()
        _, ev, seals = run([], {}, stocks, [row], dates[0], cal(0))
        _, ev, seals = run(ev, seals, stocks, [], dates[6], cal(6))
        fixed = ev[0]['netReturn5Pct']
        self.assertIsNotNone(fixed)
        old_digest = ev[0]['frozenOutcomes']['5']['inputDigest']
        changed = [b[:] for b in bars]
        changed[5][4] = 130.
        _, later, _ = run(ev, seals, {'上市1101': {'bars': changed, 'volumeUnit': 'lots', 'volumeUnitVerifiedFrom': dates[0]}}, [], dates[23], cal(23))
        self.assertEqual(later[0]['netReturn5Pct'], fixed)
        self.assertEqual(later[0]['frozenOutcomes']['5']['inputDigest'], old_digest)
        self.assertIn('20', later[0]['frozenOutcomes'])

    def test_missing_date_and_locked_exit_are_unknown_not_wins(self):
        dates, bars, cal, row, stocks = fixture()
        _, ev, seals = run([], {}, stocks, [row], dates[0], cal(0))
        no3 = [b for b in bars if b[0] != dates[3]]
        report, missing, _ = run(ev, seals, {'上市1101': {'bars': no3, 'volumeUnit': 'lots', 'volumeUnitVerifiedFrom': dates[0]}}, [], dates[7], cal(7))
        self.assertEqual(missing[0]['status5'], 'missingSessionUnclassified')
        self.assertEqual(report['sample5'], 0)
        locked = [b[:] for b in bars]
        locked[5][1:5] = [101., 101., 101., 101.]
        _, ev2, _ = run(ev, seals, {'上市1101': {'bars': locked, 'volumeUnit': 'lots', 'volumeUnitVerifiedFrom': dates[0]}}, [], dates[7], cal(7))
        self.assertEqual(ev2[0]['status5'], 'lockedExitUnresolved')

    def test_low_volume_entry_blocked(self):
        dates, bars, cal, row, stocks = fixture()
        _, ev, seals = run([], {}, stocks, [row], dates[0], cal(0))
        low = [b[:] for b in bars]
        low[1][5] = 5.
        _, result, _ = run(ev, seals, {'上市1101': {'bars': low, 'volumeUnit': 'lots', 'volumeUnitVerifiedFrom': dates[0]}}, [], dates[7], cal(7))
        self.assertEqual(result[0]['status5'], 'lowParticipationUnresolved')

    def test_no_prior_events_are_mutated(self):
        dates, _, cal, row, stocks = fixture()
        legacy = [{'date': dates[0], 'code': '2202', 'market': '上市', 'signalRulesVersion': 'r385'}]
        before = [x.copy() for x in legacy]
        run(legacy, {}, stocks, [row], dates[0], cal(0))
        self.assertEqual(legacy, before)

    def test_fingerprint_depends_on_actual_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            rels = ('collector.py','rules.py','structure_v25.py','risk_v22.py','research_cohort_r387.py')
            (d/'scripts').mkdir()
            for f in rels: (d/'scripts'/f).write_text('a')
            a = rules_fingerprint(d)
            (d/'scripts'/rels[0]).write_text('b')
            self.assertNotEqual(a, rules_fingerprint(d))

    def test_etf_stale_pending_is_warned_not_silently_deleted(self):
        row = dict(code='00406A', latestDate='2026-12-22', dividends=None,
                   distributionDetail=dict(nextExPending='2026-12-02',
                                           latest=dict(exDate='2026-11-03', amount=0.138)))
        doc = dict(kind='etf-official-eod', schema=1, asOf='2026-12-22', rows=[row], warnings=[])
        out = annotate(doc)
        self.assertGreaterEqual(len(out['warnings']), 2)
        self.assertEqual(row['distributionDetail']['nextExPending'], '2026-12-02')
        self.assertEqual(row['distributionDateStatus'], 'pastPendingUnverified')
        again = annotate(out)
        self.assertEqual(again['warnings'], out['warnings'])


if __name__ == '__main__':
    unittest.main()

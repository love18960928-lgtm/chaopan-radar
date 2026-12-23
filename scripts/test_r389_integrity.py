"""R389 adversarial checks for post-maturity integrity and duplicate price rows.

These synthetic tests do NOT validate all-market returns or corporate actions.
"""
import datetime as dt
import copy
import unittest

from research_cohort_r387 import run_cohort
from session_integrity_r388 import audit_session_continuity
from replay_r387 import replay
from merge_replay_r389 import merge_reports
from unittest.mock import patch

VER = 'r389-synthetic'


def fixture(n=26):
    days = [(dt.date(2026, 1, 1) + dt.timedelta(days=i)).isoformat() for i in range(n)]
    bars = [[d, 100., 105., 95., 101., 100.] for d in days]
    cal = lambda i: dict(schema='chaopan-taiex-daily-v1', asOf=days[i], missingMonths=[],
                         bars=[[d] for d in days[:i+1]])
    candidate = dict(date=days[0], market='上市', code='1101', name='SYNTHETIC',
                     close=101., priceConfirmed=True, priceBasis='adjusted-ohlc',
                     corporateActionCoverage='verifiedFullHistory', neck=99.)
    stocks = {'上市1101': dict(code='1101', market='上市', volumeUnit='lots',
                             volumeUnitVerifiedFrom=days[0], bars=bars)}
    return days, bars, cal, candidate, stocks


def run(ev, seals, stocks, candidates, day, calendar, *, verified=True):
    return run_cohort(ev, seals, stocks, candidates, day, day + 'T15:15:00+08:00',
                      calendar, version=VER, quote_coverage_ok=verified)


class R389MatureIntegrity(unittest.TestCase):
    def matured(self):
        days, bars, cal, candidate, stocks = fixture()
        _, events, seals = run([], {}, stocks, [candidate], days[0], cal(0))
        report, events, seals = run(events, seals, stocks, [], days[7], cal(7))
        self.assertEqual(report['sealedDayIntegrityViolations'], [])
        self.assertIn('5', seals[VER][days[0]]['outcomeDigests'])
        self.assertEqual(report['sample5'], 1)
        return days, bars, cal, candidate, stocks, events, seals

    def test_normal_resume_and_next_maturity(self):
        days, _, cal, _, stocks, events, seals = self.matured()
        report, events, seals = run(events, seals, stocks, [], days[22], cal(22))
        self.assertEqual(report['sealedDayIntegrityViolations'], [])
        self.assertEqual(report['sample5'], 1)
        self.assertEqual(report['sample10'], 1)
        self.assertEqual(report['sample20'], 1)
        self.assertCountEqual(seals[VER][days[0]]['outcomeDigests'], ['5', '10', '20'])

    def test_editing_mature_net_return_excluded(self):
        days, _, cal, _, stocks, events, seals = self.matured()
        mutated = copy.deepcopy(events)
        mutated[0]['netReturn5Pct'] = 9999.
        report, _, _ = run(mutated, seals, stocks, [], days[9], cal(9))
        self.assertIn(days[0], report['sealedDayIntegrityViolations'])
        self.assertEqual(report['sample5'], 0)
        self.assertEqual(report['outcomes5']['sealIntegrityViolated'], 1)

    def test_editing_mature_frozen_payload_excluded(self):
        days, _, cal, _, stocks, events, seals = self.matured()
        mutated = copy.deepcopy(events)
        mutated[0]['frozenOutcomes']['5']['netReturnPct'] = 999.
        report, _, _ = run(mutated, seals, stocks, [], days[9], cal(9))
        self.assertIn(days[0], report['sealedDayIntegrityViolations'])
        self.assertEqual(report['sample5'], 0)

    def test_editing_mature_outcome_status_excluded(self):
        days, _, cal, _, stocks, events, seals = self.matured()
        mutated = copy.deepcopy(events)
        mutated[0]['status5'] = 'lowParticipationUnresolved'
        report, _, _ = run(mutated, seals, stocks, [], days[9], cal(9))
        self.assertIn(days[0], report['sealedDayIntegrityViolations'])
        self.assertEqual(report['sample5'], 0)

    def test_event_entry_limit_flag_tamper_excluded(self):
        days, _, cal, _, stocks, events, seals = self.matured()
        mutated = copy.deepcopy(events)
        mutated[0]['onePriceLimit'] = True
        report, _, _ = run(mutated, seals, stocks, [], days[9], cal(9))
        self.assertIn(days[0], report['sealedDayIntegrityViolations'])
        self.assertEqual(report['sample5'], 0)

    def test_lost_maturity_seal_blocks_claim(self):
        days, _, cal, _, stocks, events, seals = self.matured()
        mutated_seals = copy.deepcopy(seals)
        del mutated_seals[VER][days[0]]['outcomeDigests']
        report, _, new_seals = run(events, mutated_seals, stocks, [], days[9], cal(9))
        self.assertEqual(report['sample5'], 0)
        self.assertGreater(report['legacyMatureOutcomesWithoutSeal'], 0)
        self.assertNotIn('outcomeDigests', new_seals[VER][days[0]])

    def test_legacy_day_without_signal_digest_cannot_mature(self):
        days, _, cal, candidate, stocks = fixture()
        _, events, seals = run([], {}, stocks, [candidate], days[0], cal(0))
        del seals[VER][days[0]]['eventDigest']
        report, result, _ = run(events, seals, stocks, [], days[7], cal(7))
        self.assertEqual(report['sealedLegacyDaysWithoutDigest'], 1)
        self.assertIn(days[0], report['sealedDayIntegrityViolations'])
        self.assertEqual(report['sample5'], 0)
        self.assertNotIn('5', result[0]['frozenOutcomes'])

    def test_missing_original_seal_is_not_auto_recreated(self):
        days, _, cal, _, stocks, events, seals = self.matured()
        del seals[VER][days[0]]
        report, _, updated_seals = run(events, seals, stocks, [], days[9], cal(9))
        self.assertIn(days[0], report['sealedDayIntegrityViolations'])
        self.assertEqual(report['sample5'], 0)
        self.assertNotIn(days[0], updated_seals[VER])

    def test_quote_correction_does_not_rewrite_frozen_return(self):
        days, bars, cal, _, stocks, events, seals = self.matured()
        old_return = events[0]['netReturn5Pct']
        changed = [row.copy() for row in bars]
        changed[5][4] = 104.
        stocks['上市1101']['bars'] = changed
        report, latest, _ = run(events, seals, stocks, [], days[9], cal(9))
        self.assertEqual(report['sealedDayIntegrityViolations'], [])
        self.assertEqual(report['frozenSourceCorrectionCount'], 1)
        self.assertEqual(latest[0]['netReturn5Pct'], old_return)
        self.assertEqual(report['sample5'], 0)
        self.assertEqual(report['outcomes5']['sourceRevisionUnresolved'], 1)

    def test_dup_history_cannot_silently_override_a_bar(self):
        days, bars, cal, cand, stocks = fixture()
        _, ev, seals = run([], {}, stocks, [cand], days[0], cal(0))
        mutated = [row.copy() for row in bars]
        duplicate = mutated[1].copy()
        duplicate[4] = 104.
        mutated.insert(2, duplicate)
        stocks['上市1101']['bars'] = mutated
        report, ev, _ = run(ev, seals, stocks, [], days[7], cal(7))
        self.assertEqual(report['sample5'], 0)
        self.assertEqual(ev[0]['status5'], 'duplicateSessionUnresolved')

    def test_unsorted_history_cannot_be_assumed_chronological(self):
        days, bars, cal, cand, stocks = fixture()
        _, ev, seals = run([], {}, stocks, [cand], days[0], cal(0))
        mutated = [row.copy() for row in bars]
        mutated[1], mutated[2] = mutated[2], mutated[1]
        stocks['上市1101']['bars'] = mutated
        report, ev, _ = run(ev, seals, stocks, [], days[7], cal(7))
        self.assertEqual(report['sample5'], 0)
        self.assertEqual(ev[0]['status5'], 'unorderedSessionUnresolved')

    def test_session_audit_detects_duplicate_dates_without_inventing_cause(self):
        days, bars, cal, _, stocks = fixture()
        rows = [row.copy() for row in bars]
        rows.insert(3, bars[2].copy())
        stocks['上市1101']['bars'] = rows
        report = audit_session_continuity(stocks, cal(25), days[25], lookback=26)
        self.assertEqual(report['duplicateDateCases'], 1)
        self.assertEqual(report['duplicateDateStocks'], 1)
        self.assertFalse(report['performanceEligible'])

    def test_quarantine_without_verified_master_even_after_integrity_pass(self):
        days, _, cal, cand, stocks = fixture()
        _, ev, seals = run([], {}, stocks, [cand], days[0], cal(0), verified=False)
        report, ev, _ = run(ev, seals, stocks, [], days[7], cal(7), verified=False)
        self.assertEqual(report['sample5'], 0)
        self.assertEqual(ev[0]['status5'], 'securityMasterUnverified')

    def test_empty_day_seal_still_rejects_backfill(self):
        days, _, cal, cand, stocks = fixture()
        report, ev, seals = run([], {}, stocks, [], days[0], cal(0))
        self.assertEqual(report['sealedZeroSignalDays'], 1)
        report, ev, _ = run(ev, seals, stocks, [cand], days[0], cal(0))
        self.assertEqual(len(ev), 0)
        self.assertEqual(report['rejectedSameDayLateSignals'], 1)


class R389ShardedReplay(unittest.TestCase):
    def inputs(self):
        days = [(dt.date(2025, 1, 1) + dt.timedelta(days=i)).isoformat()
                for i in range(210)]
        stocks = [dict(market='上市', code=code,
                       bars=[[d, 100., 105., 95., 101., 100.] for d in days])
                  for code in ('1101', '1102', '1103')]
        calendar = dict(schema='chaopan-taiex-daily-v1', asOf=days[-1],
                        missingMonths=[], bars=[[d] for d in days])
        return {'stocks': stocks}, calendar

    def breakout(self, prefix, **kwargs):
        return dict(priceBreakout=True, cycle=dict(eventDate=prefix[-1][0],
                     levelKnownBy=prefix[-2][0]))

    def test_shards_match_single_pass_without_cherry_pick(self):
        history, calendar = self.inputs()
        options = dict(trading_days=3, max_stocks=0, source_fingerprint='same archive',
                       model_fingerprint='same rules')
        with patch('replay_r387.cycle_judgement', self.breakout):
            whole = replay(history, calendar, **options)
            a = replay(history, calendar, shard_index=0, shard_count=2, **options)
            b = replay(history, calendar, shard_index=1, shard_count=2, **options)
        combined = merge_reports([b,a])
        self.assertTrue(a['fullHistoricalArchiveRequested'])
        self.assertEqual([a['sampledStocks'], b['sampledStocks']], [2,1])
        self.assertEqual(combined['confirmedEvents'], whole['confirmedEvents'])
        self.assertEqual(combined['scans'], whole['scans'])
        self.assertEqual(combined['events'], sorted(whole['events'], key=lambda x:
                         (x['date'], x['market'], x['code'])))
        self.assertIsNone(combined['winRate'])
        self.assertFalse(combined['oosValidated'])

    def test_zero_volume_or_invalid_bar_not_discovered_as_breakout(self):
        history, calendar = self.inputs()
        history['stocks'][0]['bars'][-3][5] = 0
        history['stocks'][1]['bars'][-2][2] = 1  # impossible high
        with patch('replay_r387.cycle_judgement', self.breakout):
            report = replay(history, calendar, trading_days=3, max_stocks=0)
        self.assertGreaterEqual(report['excludedDueToInvalidOrZeroVolumeSessions'], 5)
        self.assertEqual(report['scans'], 4)  # unaffected prefixes remain eligible
        self.assertEqual(report['confirmedEvents'], 4)

    def test_merge_rejects_partial_or_duplicate_shards(self):
        history, calendar = self.inputs()
        options = dict(trading_days=3, max_stocks=0, source_fingerprint='same archive',
                       model_fingerprint='same rules', shard_count=2)
        with patch('replay_r387.cycle_judgement', self.breakout):
            a = replay(history,calendar,shard_index=0,**options)
            b = replay(history,calendar,shard_index=1,**options)
        with self.assertRaises(ValueError): merge_reports([a])
        with self.assertRaises(ValueError): merge_reports([a,a])
        changed = copy.deepcopy(b)
        changed['sourceFingerprint'] = 'other archive'
        with self.assertRaises(ValueError): merge_reports([a,changed])
        changed = copy.deepcopy(b)
        changed['modelFingerprint'] = 'modified source rules'
        with self.assertRaises(ValueError): merge_reports([a,changed])
        changed = copy.deepcopy(b)
        changed['events'] = []
        with self.assertRaises(ValueError): merge_reports([a,changed])

    def test_invalid_shard_and_duplicate_security_rejected(self):
        history, calendar = self.inputs()
        with self.assertRaises(ValueError):
            replay(history,calendar,trading_days=3,shard_index=2,shard_count=2)
        history['stocks'].append(copy.deepcopy(history['stocks'][0]))
        with self.assertRaises(ValueError):
            replay(history,calendar,trading_days=3)


if __name__ == '__main__':
    unittest.main()

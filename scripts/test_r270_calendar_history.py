import datetime as dt
import json
import unittest
from unittest.mock import patch
import update_taiex_daily as src
from test_r225_index_overlap import snapshot, fetch, TODAY, ns

class CalendarHistory(unittest.TestCase):
    def test_extended_history_cap(self):
        obj=src.produce(TODAY,fetch,60)
        expected=sorted({row[0] for month in src.months_back(TODAY,60) for row in fetch(month,'TAIEX/MI_5MINS_HIST')})
        self.assertEqual(src.HISTORY_LIMIT,20000)
        self.assertEqual([b[0] for b in obj['bars']],expected)
        self.assertGreater(len(obj['bars']),1200)
        with patch.object(src,'HISTORY_LIMIT',1200):
            capped=src.produce(TODAY,fetch,60)
        self.assertEqual([b[0] for b in capped['bars']],expected[-1200:])
        self.assertEqual(len(obj['months']),60)
        self.assertEqual(obj['missingMonths'],[])
        self.assertEqual(obj['asOf'],TODAY.isoformat())
    def test_invalid_month_request(self):
        for n in (0,15,61,True,'36'):
            with self.assertRaises(ValueError):src.produce(TODAY,fetch,n)
    def test_expansion_retains_verified_volume_and_latest(self):
        old=snapshot(); out=src.expand_history(old,TODAY,42,fetch,minimum=old['asOf'])
        self.assertGreater(len(out['bars']),780)
        self.assertEqual(out['bars'][-185:-1],old['bars'])
        self.assertEqual(out['asOf'],TODAY.isoformat())
    def test_missing_month_fails(self):
        def incomplete(month,report):
            if month==dt.date(2025,3,1): raise RuntimeError('simulated missing month')
            return fetch(month,report)
        old=snapshot(); before=json.dumps(old)
        with self.assertRaisesRegex(ValueError,'Incomplete historical months'):src.expand_history(old,TODAY,42,incomplete)
        self.assertEqual(json.dumps(old),before)
    def test_price_conflict(self):
        old=snapshot();old['bars'][-1][4]=100
        with self.assertRaisesRegex(ValueError,'OHLC conflict'):src.expand_history(old,TODAY,36,fetch)
    def test_missing_known_date(self):
        old=snapshot()
        def omit(month,report):return [r for r in fetch(month,report) if r[0]!='2026-11-25']
        with self.assertRaisesRegex(ValueError,'Incomplete historical overlap'):src.expand_history(old,TODAY,36,omit)
    def test_shorter_expansion_keeps_older_verified_bars(self):
        old=snapshot(900);out=src.expand_history(old,TODAY,16,fetch)
        self.assertEqual(out['bars'][:-1],old['bars'])
    def test_unverified_older_prefix_cannot_be_certified(self):
        old=snapshot(900);old['missingMonths']=['unknown']
        with self.assertRaisesRegex(ValueError,'Unverified older history'):src.expand_history(old,TODAY,16,fetch)
    def test_regular_refresh_does_not_truncate_older_history(self):
        old=snapshot(900);out=ns['update'](old,TODAY.isoformat(),fetch,refresh=True)
        self.assertEqual(out['bars'][:-1],old['bars'])
    def test_missing_target_stops(self):
        with self.assertRaisesRegex(ValueError,'Required index date'):src.expand_history(snapshot(),TODAY,36,fetch,minimum='2026-11-28')
    def test_repeated_expansion_no_duplicate_dates(self):
        old=src.expand_history(snapshot(),TODAY,42,fetch);out=src.expand_history(old,TODAY,42,fetch)
        self.assertEqual(out['bars'],old['bars'])
        self.assertEqual(len({b[0] for b in out['bars']}),len(out['bars']))

if __name__=='__main__':unittest.main()

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import update_institutions as t86

DAY = '2026-11-27'

def record(day=DAY):
    return {'date':day,'foreignNetShares':1000,'trustNetShares':-500,'dealerNetShares':100,'totalNetShares':600}

def candidate(code, market='上市', date=DAY, inst=None):
    return {'code':code,'market':market,'date':date,'close':100,'institutional':inst}

class TestT86Unavailable(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'radar.json'
    def write(self, rows):
        self.path.write_text(json.dumps({'asOf':DAY,'candidates':rows,'institutionalCoverage':{'matchedToStockCount':len(rows)}},ensure_ascii=False),encoding='utf-8')
    def read(self):
        return json.loads(self.path.read_text(encoding='utf-8'))
    def assert_gate(self, obj):
        rows=[c for c in obj['candidates'] if c.get('market')=='上市' and (c.get('institutional') or {}).get('date')==obj['asOf']]
        if obj['institutionalCoverage'].get('status')=='unavailable':
            self.assertFalse(rows)
        else:
            self.assertTrue(rows)
    def test_screenshot_191_same_day(self):
        self.write([candidate(str(i),inst=record()) for i in range(191)])
        t86.mark_unavailable(self.path,'RemoteDisconnected')
        obj=self.read(); self.assert_gate(obj)
        self.assertEqual(obj['institutionalCoverage']['removedUnverifiedCandidateRecords'],191)
        self.assertEqual(obj['institutionalCoverage']['matchedToStockCount'],0)
        self.assertEqual(obj['asOf'],DAY)
    def test_stale_and_same_day_removed_otc_preserved(self):
        rows=[candidate('2454',inst=record()),candidate('1303',inst=record('2026-11-26')),candidate('1234'),candidate('1235','上櫃',inst=record())]
        self.write(rows); t86.mark_unavailable(self.path,'unavailable'); obj=self.read();self.assert_gate(obj)
        self.assertEqual(obj['candidates'][3],rows[3]);self.assertEqual(obj['candidates'][0]['close'],100)
        self.assertTrue(all(not c.get('institutional') for c in obj['candidates'][:3]))
    def test_repeated_unavailable(self):
        self.write([candidate('2454',inst=record())]);t86.mark_unavailable(self.path,'first');t86.mark_unavailable(self.path,'second'); obj=self.read();self.assert_gate(obj)
        self.assertEqual(obj['institutionalCoverage']['removedUnverifiedCandidateRecords'],0)
    def test_recovery_removes_unmatched_and_preserves_otc(self):
        otc=candidate('1235','上櫃',inst=record())
        self.write([candidate('2454',inst=record()),candidate('1303',inst=record()),candidate('9999',date='2026-11-26',inst=record()),otc])
        with patch.object(t86,'parse_t86',return_value={'2454':record(),'9999':record()}):
            self.assertEqual(t86.run(self.path,fetcher=lambda url:{}),1)
        obj=self.read(); self.assert_gate(obj)
        self.assertEqual(obj['institutionalCoverage']['matchedToStockCount'],1)
        self.assertFalse(obj['candidates'][1].get('institutional'));self.assertFalse(obj['candidates'][2].get('institutional'))
        self.assertEqual(obj['candidates'][3],otc)
    def test_hard_failure_preserves_file(self):
        self.write([candidate('2454',inst=record())]); before=self.path.read_bytes()
        with patch.object(t86,'parse_t86',side_effect=ValueError('malformed schema')):
            with self.assertRaises(ValueError):t86.run(self.path,fetcher=lambda url:{})
        self.assertEqual(before,self.path.read_bytes())
    def test_zero_matches_preserves_file(self):
        self.write([candidate('2454',inst=record())]);before=self.path.read_bytes()
        with patch.object(t86,'parse_t86',return_value={'1303':record()}):
            with self.assertRaises(ValueError):t86.run(self.path,fetcher=lambda url:{})
        self.assertEqual(before,self.path.read_bytes())

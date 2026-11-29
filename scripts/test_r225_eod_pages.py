import unittest
from unittest.mock import Mock
import verify_eod_pages_r225 as p

class EodPages(unittest.TestCase):
    def setUp(self):
        self.expected={x:p.sha(x.encode()) for x in (*p.PATHS,p.OPTIONAL)}
        self.fetch=Mock(side_effect=self.expected.__getitem__)
        self.trigger=Mock(); self.latest=Mock(return_value=self.expected); self.sleep=Mock()
    def run_verify(self):
        p.verify(self.expected,self.fetch,self.trigger,self.latest,attempts=2,sleep=self.sleep)
    def test_all_files(self):
        self.run_verify(); self.assertEqual(self.fetch.call_count,18);self.trigger.assert_not_called()
    def test_stale_index_short_circuit(self):
        self.fetch.return_value='wrong';self.fetch.side_effect=None
        with self.assertRaisesRegex(RuntimeError,'does not yet match'):self.run_verify()
        self.assertEqual(self.fetch.call_count,2);self.trigger.assert_called_once()
    def test_partial_payload(self):
        self.fetch.side_effect=lambda x:'wrong' if x=='data/stock-lookup/9.json' else self.expected[x]
        with self.assertRaises(RuntimeError):self.run_verify()
        self.trigger.assert_called_once()
    def test_retry_then_success(self):
        n=0
        def fetch(x):
            nonlocal n
            n+=1
            return 'wrong' if n==1 else self.expected[x]
        self.fetch.side_effect=fetch;self.run_verify();self.trigger.assert_called_once();self.sleep.assert_called_once()
    def test_network_failure(self):
        self.fetch.side_effect=OSError('offline')
        with self.assertRaises(RuntimeError):self.run_verify()
    def test_concurrent_main_change(self):
        self.latest.return_value={**self.expected,'data/radar.json':'new'}
        with self.assertRaisesRegex(RuntimeError,'changed'):self.run_verify()
    def test_manifest_without_optional(self):
        self.assertEqual(set(p.manifest(lambda x:x.encode(),lambda x:False)),set(p.PATHS))
    def test_manifest_with_optional(self):
        self.assertEqual(p.manifest(lambda x:x.encode(),lambda x:True),self.expected)
    def test_missing_required(self):
        with self.assertRaises(FileNotFoundError):p.manifest(Mock(side_effect=FileNotFoundError),lambda x:False)
    def test_real_data_if_available(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        if not (root/'data/universe.json').exists(): self.skipTest('snapshot not available')
        expected=p.manifest(lambda x:(root/x).read_bytes(),lambda x:(root/x).exists())
        self.assertEqual(len(expected),18)
        self.assertEqual(p.check(expected,lambda x:p.sha((root/x).read_bytes())),(True,None))


import unittest
from unittest.mock import Mock, patch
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
        self.latest.side_effect=[self.expected,{**self.expected,'data/radar.json':'new'}]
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


    def test_remote_changed_before_verification(self):
        self.latest.return_value={**self.expected,'data/radar.json':'different'}
        with self.assertRaisesRegex(RuntimeError,'before Pages verification'):self.run_verify()
        self.fetch.assert_not_called(); self.trigger.assert_not_called()

    def test_remote_changed_before_trigger(self):
        self.fetch.side_effect=lambda x:'wrong'
        self.latest.side_effect=[self.expected,{**self.expected,'data/radar.json':'different'}]
        with self.assertRaisesRegex(RuntimeError,'before Pages build'):self.run_verify()
        self.trigger.assert_not_called()

    def test_main_pins_local_head(self):
        with patch.object(p,'git',return_value=b'local-commit\n'), patch.object(p,'ref_manifest',return_value=self.expected) as manifest, patch.object(p,'snapshot_day',return_value='2026-11-26') as day, patch.object(p,'verify') as verify, patch.dict(p.os.environ,{},clear=True):
            p.main()
            manifest.assert_called_once_with('local-commit'); day.assert_called_once_with('local-commit')
            self.assertEqual(verify.call_args.args[0],self.expected)

    def test_date_disagreement(self):
        with patch.object(p,'git',side_effect=[b'{"asOf":"2026-11-26"}',b'{"asOf":"2026-11-25"}']):
            with self.assertRaisesRegex(ValueError,'mismatched'):p.snapshot_day('head')

    def test_future_date(self):
        with patch.object(p,'git',return_value=b'{"asOf":"2099-01-01"}'):
            with self.assertRaisesRegex(ValueError,'Future'):p.snapshot_day('head')

    def test_verified_date_not_today(self):
        with patch.object(p,'git',return_value=b'{"asOf":"2026-11-26"}'):
            self.assertEqual(p.snapshot_day('head'),'2026-11-26')

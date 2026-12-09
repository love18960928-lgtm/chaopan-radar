import datetime as dt
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import update_taiex_daily as src
from test_r225_index_overlap import snapshot, TODAY

class ManualIndex(unittest.TestCase):
    def test_volume_preserved(self):
        old=snapshot();new=snapshot(300)
        for b in new['bars']: b[5]=None
        out=src.protect_manual_refresh(old,new,TODAY)
        self.assertEqual(out['bars'][-184:],old['bars'])
    def test_old_date(self):
        with self.assertRaisesRegex(ValueError,'Older'):src.protect_manual_refresh(snapshot(),snapshot(last='2026-11-25'),TODAY)
    def test_price_conflict(self):
        old=snapshot();new=snapshot();new['bars'][-1][4]=100
        with self.assertRaisesRegex(ValueError,'OHLC conflict'):src.protect_manual_refresh(old,new,TODAY)
    def test_gap(self):
        old=snapshot();new=snapshot();new['bars'].pop(100)
        with self.assertRaisesRegex(ValueError,'Incomplete'):src.protect_manual_refresh(old,new,TODAY)
    def test_short_refresh(self):
        old=snapshot(); new=snapshot(60)
        self.assertEqual(src.protect_manual_refresh(old,new,TODAY)['bars'],old['bars'])
    def test_rollover(self):
        old=snapshot(src.HISTORY_LIMIT);new=snapshot(src.HISTORY_LIMIT,last='2026-11-27')
        self.assertEqual(src.protect_manual_refresh(old,new,TODAY)['bars'],new['bars'])
    def test_bad_volume(self):
        old=snapshot();new=snapshot();new['bars'][-1][5]=False
        with self.assertRaisesRegex(ValueError,'volume'):src.protect_manual_refresh(old,new,TODAY)
    def test_cli_keeps_file(self):
        with TemporaryDirectory() as tmp:
            cwd=os.getcwd()
            try:
                os.chdir(tmp); p=Path('data/taiex-daily.json');p.parent.mkdir();p.write_text(json.dumps(snapshot()));old=p.read_bytes()
                incoming=snapshot(); incoming['bars'].pop(100)
                with patch.object(src,'produce',return_value=incoming):
                    with self.assertRaisesRegex(ValueError,'Incomplete'):src.main()
                self.assertEqual(p.read_bytes(),old);self.assertFalse(p.with_suffix('.json.tmp').exists())
            finally:os.chdir(cwd)

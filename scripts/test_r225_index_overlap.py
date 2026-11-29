"""Offline tests of the actual TAIEX workflow's historical data merge."""
import datetime as dt
from pathlib import Path
import unittest
from unittest.mock import patch
import update_taiex_daily as src

ROOT=Path(__file__).resolve().parents[1]
TODAY=dt.date(2026,11,27)
text=(ROOT/'.github/workflows/taiex-daily.yml').read_text()
body=text.split("<<'PYINDEX'\n",1)[1].split('\n          PYINDEX',1)[0]
ns={'__name__':'test_index_workflow'}
exec(compile('\n'.join(line[10:] for line in body.splitlines()),'taiex-workflow','exec'),ns)
ns['today']=TODAY

def snapshot(n=184, last='2026-11-26'):
    end=dt.date.fromisoformat(last)
    days=[]
    while len(days)<n:
        if end.weekday()<5: days.append(end.isoformat())
        end-=dt.timedelta(days=1)
    return {'schema':'chaopan-taiex-daily-v1','source':'TWSE/TAIEX/MI_5MINS_HIST','asOf':last,'bars':[[d,100,102,99,101,12345] for d in reversed(days)],'missingMonths':[]}

def fetch(month,report):
    if report!='TAIEX/MI_5MINS_HIST':return []
    return [[d.isoformat(),100,102,99,101] for i in range(31) if (d:=month+dt.timedelta(days=i)).month==month.month and d<=TODAY and d.weekday()<5]

class IndexOverlap(unittest.TestCase):
    def test_wrong_month(self):
        with self.assertRaisesRegex(ValueError,'wrong-month'):src.parse_month_ohlc([['2026-10-30',100,102,99,101]],TODAY)
    def test_empty_month(self):
        with self.assertRaises(ValueError):src.parse_month_ohlc([],TODAY)
    def test_valid_month(self):self.assertIn('2026-11-27',src.parse_month_ohlc(fetch(TODAY,'TAIEX/MI_5MINS_HIST'),TODAY))
    def test_overlap_volume(self):
        old=snapshot()['bars'][-1]; new=old[:5]+[None];d=old[0]
        self.assertEqual(src.preserve_verified_overlap({d:old},{d:new})[d],old)
    def test_new_verified_volume_retained(self):
        old=snapshot()['bars'][-1];new=old[:5]+[500];d=old[0]
        self.assertEqual(src.preserve_verified_overlap({d:old},{d:new})[d],new)
    def test_overlap_price_conflict(self):
        old=snapshot()['bars'][-1];new=old[:];new[4]=100;d=old[0]
        with self.assertRaisesRegex(ValueError,'OHLC conflict'):src.preserve_verified_overlap({d:old},{d:new})
    def test_full_backfill_preserves_volume(self):
        old=snapshot();new=snapshot(300)
        for b in new['bars']:b[5]=None
        with patch.object(src,'produce',return_value=new):out=ns['update'](old,old['asOf'],fetch)
        self.assertEqual(len(out['bars']),300);self.assertEqual(out['bars'][-184:],old['bars'])
    def test_full_conflict_retains_old(self):
        old=snapshot();new=snapshot(300);new['bars'][-1][4]=100
        with patch.object(src,'produce',return_value=new):self.assertIs(ns['update'](old,old['asOf'],fetch),old)
    def test_incremental_no_volume(self):
        old=snapshot(280);out=ns['update'](old,'2026-11-27',fetch)
        self.assertEqual(out['bars'][:-1],old['bars']);self.assertIsNone(out['bars'][-1][5]);self.assertEqual(out['asOf'],'2026-11-27')
    def test_incremental_wrong_month(self):
        old=snapshot(280)
        with self.assertRaisesRegex(ValueError,'wrong-month'):ns['update'](old,'2026-11-27',lambda m,r:[['2026-09-30',100,102,99,101]])
    def test_incremental_conflict(self):
        old=snapshot(280)
        def conflicting(m,r):
            rows=fetch(m,r)
            for b in rows:b[4]=100
            return rows
        with self.assertRaisesRegex(ValueError,'OHLC conflict'):ns['update'](old,'2026-11-27',conflicting)
    def test_no_new_date(self):
        old=snapshot(280)
        with self.assertRaisesRegex(RuntimeError,'required stock date'):ns['update'](old,'2026-11-27',lambda m,r:[b for b in fetch(m,r) if b[0]!='2026-11-27'])

"""Offline regressions against the actual embedded workflow code, no network."""
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import update_taiex_daily as src

ROOT=Path(__file__).resolve().parents[1]
INDEX=ROOT/'.github/workflows/taiex-daily.yml'
EOD=ROOT/'.github/workflows/eod-radar.yml'
DAY=dt.date(2026,11,27)

def body(path, label):
    text=path.read_text(encoding='utf-8')
    s=text.split("<<'"+label+"'\n",1)[1].split('\n          '+label,1)[0]
    return '\n'.join(line[10:] for line in s.splitlines())

def snapshot(last='2026-11-26', n=280):
    end=dt.date.fromisoformat(last); days=[]
    while len(days)<n:
        if end.weekday()<5: days.append(end.isoformat())
        end-=dt.timedelta(days=1)
    return {'schema':'chaopan-taiex-daily-v1','source':'TWSE/TAIEX/MI_5MINS_HIST','asOf':last,'bars':[[d,100,102,99,101,12345] for d in reversed(days)],'missingMonths':[]}

def fetch(month,report,latest=DAY):
    if report!='TAIEX/MI_5MINS_HIST': return []
    return [[d.isoformat(),100,102,99,101] for i in range(31) if (d:=month+dt.timedelta(days=i)).month==month.month and d<=latest and d.weekday()<5]

def index_ns():
    ns={'__name__':'test_index'}
    exec(compile(body(INDEX,'PYINDEX'),'workflow','exec'),ns)
    ns['today']=DAY
    return ns

class IndexRefresh(unittest.TestCase):
    def test_scheduled_fetch_when_old_date_present(self):
        old=snapshot();out=index_ns()['update'](old,old['asOf'],fetch,refresh=True)
        self.assertEqual(out['asOf'],'2026-11-27');self.assertEqual(out['bars'][:-1],old['bars'])
    def test_unchanged_holiday_does_not_rewrite(self):
        old=snapshot();out=index_ns()['update'](old,old['asOf'],lambda m,r:fetch(m,r,dt.date(2026,11,26)),refresh=True)
        self.assertIs(out,old)
    def test_old_date_present_nonrefresh(self):
        old=snapshot();out=index_ns()['update'](old,old['asOf'],lambda *a: self.fail('unexpected fetch'),refresh=False)
        self.assertIs(out,old)
    def test_source_error_not_certified(self):
        old=snapshot()
        with self.assertRaises(RuntimeError):index_ns()['update'](old,old['asOf'],lambda *a: (_ for _ in ()).throw(RuntimeError('offline')),refresh=True)
    def test_newer_required_date_unavailable(self):
        old=snapshot()
        with self.assertRaisesRegex(RuntimeError,'required stock date'):index_ns()['update'](old,'2026-11-27',lambda m,r:fetch(m,r,dt.date(2026,11,26)),refresh=True)
    def test_future_bar_filtered(self):
        ns=index_ns();ns['today']=dt.date(2026,11,26);old=snapshot();out=ns['update'](old,old['asOf'],fetch,refresh=True)
        self.assertEqual(out['asOf'],'2026-11-26')
    def test_overlap_conflict_rejected(self):
        def conflict(m,r):
            rows=fetch(m,r)
            for row in rows:row[4]=100
            return rows
        with self.assertRaisesRegex(ValueError,'OHLC conflict'):index_ns()['update'](snapshot(),'2026-11-26',conflict,refresh=True)

class EodDate(unittest.TestCase):
    def run_step(self,label,*,index=None,radar_day='2026-11-26',universe_day=None,mode='minimum',expected='2026-11-27',raw='',trigger='schedule',hour=16,index_day='2026-11-27',market_day=None,universe_market_day=None,missing_markets=False):
        oldcwd=os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                os.chdir(tmp);Path('data').mkdir();Path('storage').mkdir()
                universe_day=universe_day or radar_day
                def obj(day):return {'asOf':day,'mode':'live','marketAsOf':{'上市':day,'上櫃':market_day or day}}
                radar,universe=obj(radar_day),obj(universe_day)
                if universe_market_day is not None: universe['marketAsOf']['上櫃']=universe_market_day
                if missing_markets: radar.pop('marketAsOf')
                Path('data/radar.json').write_text(json.dumps(radar));Path('data/universe.json').write_text(json.dumps(universe))
                Path('storage/history.json').write_text('{"stocks":[]}')
                if index is not False:Path('data/taiex-daily.json').write_text(json.dumps(index if index is not None else snapshot(index_day)))
                env={'GITHUB_ENV':str(Path(tmp)/'env'),'GITHUB_OUTPUT':str(Path(tmp)/'output'),'EOD_TRIGGER':trigger,'RAW_EXPECTED_TRADE_DATE':raw,'EOD_EXPECTED_TRADE_DATE':expected,'EOD_EXPECTED_DATE_MODE':mode}
                code=body(EOD,label).replace('now=datetime.now(timezone(timedelta(hours=8)))',f'now=datetime(2026,11,27,{hour},0,tzinfo=timezone(timedelta(hours=8)))')
                with patch.dict(os.environ,env,clear=True),contextlib.redirect_stdout(io.StringIO()):exec(compile(code,label,'exec'),{})
                p=Path(tmp)/('output' if label=='PYBACKUP' else 'env')
                return p.read_text() if p.exists() else ''
            finally:os.chdir(oldcwd)
    def test_auto_minimum(self):self.assertIn('EOD_EXPECTED_DATE_MODE=minimum',self.run_step('PYPREFLIGHT'))
    def test_morning_yesterday_minimum(self):self.assertIn('EOD_EXPECTED_TRADE_DATE=2026-11-26',self.run_step('PYPREFLIGHT',hour=8,index_day='2026-11-26'))
    def test_morning_today_not_certified(self):self.assertIn('EOD_EXPECTED_DATE_MODE=none',self.run_step('PYPREFLIGHT',hour=8))
    def test_manual_exact(self):self.assertIn('EOD_EXPECTED_DATE_MODE=exact',self.run_step('PYPREFLIGHT',raw='2026/11/26',trigger='workflow_dispatch'))
    def test_future_requested_date_rejected(self):
        with self.assertRaises(SystemExit):self.run_step('PYPREFLIGHT',raw='2026-11-28')
    def test_manual_current_date_before_cutoff_blocked(self):
        with self.assertRaises(SystemExit):self.run_step('PYPREFLIGHT',raw='2026-11-27',trigger='workflow_dispatch',hour=8)
    def test_manual_current_date_at_cutoff_passes(self):
        self.assertIn('EOD_EXPECTED_DATE_MODE=exact',self.run_step('PYPREFLIGHT',raw='2026-11-27',trigger='workflow_dispatch',hour=14))
    def test_eod_current_date_before_cutoff_blocked(self):
        with self.assertRaisesRegex(SystemExit,'Invalid or inconsistent'):self.run_step('PYDATE',radar_day='2026-11-27',hour=8,expected='',mode='none')
    def test_eod_prior_date_before_cutoff_passes(self):
        self.run_step('PYDATE',radar_day='2026-11-26',hour=8,expected='2026-11-26')
    def test_backup_current_date_before_cutoff_runs(self):
        self.assertIn('run_update=true',self.run_step('PYBACKUP',radar_day='2026-11-27',hour=8,index_day='2026-11-26'))
    def test_backup_prior_date_before_cutoff_skips(self):
        self.assertIn('run_update=false',self.run_step('PYBACKUP',hour=8,index_day='2026-11-26'))
    def test_backup_malformed_date_runs(self):
        self.assertIn('run_update=true',self.run_step('PYBACKUP',radar_day='2026-11-2x',index_day='2026-11-26'))
    def test_stale_eod_blocked(self):
        with self.assertRaises(SystemExit):self.run_step('PYDATE')
    def test_same_day_eod_passes(self):self.run_step('PYDATE',radar_day='2026-11-27')
    def test_newer_eod_passes_minimum(self):self.run_step('PYDATE',radar_day='2026-11-27',expected='2026-11-26')
    def test_newer_eod_blocked_exact(self):
        with self.assertRaises(SystemExit):self.run_step('PYDATE',radar_day='2026-11-27',expected='2026-11-26',mode='exact')
    def test_inconsistent_dates_blocked(self):
        with self.assertRaises(SystemExit):self.run_step('PYDATE',radar_day='2026-11-27',universe_day='2026-11-26')
    def test_mixed_market_dates_blocked(self):
        with self.assertRaisesRegex(SystemExit,'marketAsOf mismatch'):self.run_step('PYDATE',radar_day='2026-11-27',market_day='2026-11-26')
    def test_universe_market_date_blocked(self):
        with self.assertRaisesRegex(SystemExit,'marketAsOf mismatch'):self.run_step('PYDATE',radar_day='2026-11-27',universe_market_day='2026-11-26')
    def test_missing_market_dates_blocked(self):
        with self.assertRaisesRegex(SystemExit,'marketAsOf mismatch'):self.run_step('PYDATE',radar_day='2026-11-27',missing_markets=True)
    def test_backup_stale_runs(self):self.assertIn('run_update=true',self.run_step('PYBACKUP'))
    def test_backup_current_skips(self):self.assertIn('run_update=false',self.run_step('PYBACKUP',radar_day='2026-11-27'))
    def test_backup_incomplete_market_runs(self):self.assertIn('run_update=true',self.run_step('PYBACKUP',radar_day='2026-11-27',market_day='2026-11-26'))
    def test_backup_old_index_is_not_holiday_proof(self):self.assertIn('run_update=true',self.run_step('PYBACKUP',index_day='2026-11-26'))
    def test_old_index_and_old_stocks_block_after_cutoff(self):
        with self.assertRaisesRegex(SystemExit,'Current-date EOD'):self.run_step('PYDATE',expected='2026-11-26',index_day='2026-11-26')
    def test_manual_historical_exact_still_allowed(self):
        self.run_step('PYDATE',expected='2026-11-26',mode='exact',trigger='workflow_dispatch')

if __name__=='__main__':unittest.main()

"""Verify OTC JSON published via Pages against current main, including unchanged commits."""
import datetime as dt
import hashlib
import json
import os
import subprocess
import time
from verify_eod_pages_r225 import fetch_hash, trigger_pages

PATH = 'data/otc-daily.json'
def git(*args):
    return subprocess.check_output(['git', *args])
def latest():
    git('fetch','--no-tags','origin','+refs/heads/main:refs/remotes/origin/main')
    ref = git('rev-parse','origin/main').decode().strip()
    def read(path):
        return git('show',ref+':'+path)
    otc = read(PATH)
    radar = json.loads(read('data/radar.json'))
    intel = json.loads(read('data/market-intel.json'))
    dates = [radar.get('asOf'), (intel.get('indices',{}).get('otc') or {}).get('date')]
    days = [d for d in dates if isinstance(d,str) and d]
    return otc,max(days,default='')
def verified_date(raw,required,today):
    obj=json.loads(raw)
    day=obj.get('asOf')
    bars=obj.get('bars') or []
    dates=[b[0] for b in bars]
    if obj.get('schema')!='chaopan-otc-daily-v1' or obj.get('source')!='TPEx/tpex_index' or len(bars)<120 or dates!=sorted(set(dates)) or day!=dates[-1]:
        raise ValueError('Invalid OTC snapshot')
    if dt.date.fromisoformat(day)>today or (required and dt.date.fromisoformat(required)>today):
        raise ValueError('Future OTC date')
    if required and day<required:
        raise ValueError('OTC date '+day+' is older than '+required)
    return day
def verify(latest,fetch,trigger,expected='',attempts=18,sleep=time.sleep,today=None):
    today=today or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    raw,reference=latest()
    required=max(expected,reference)
    day=verified_date(raw,required,today)
    digest=hashlib.sha256(raw).hexdigest()
    requested=False
    for i in range(attempts):
        try: matched=fetch(PATH)==digest
        except (OSError,ValueError): matched=False
        if matched:
            # A new commit or newer reference means these bytes are no longer sufficient.
            newer,ref=latest()
            if newer!=raw or max(expected,ref)>day:
                raise RuntimeError('OTC main or reference changed; next run must verify newer data')
            return day
        if not requested:
            trigger();requested=True
        if i+1<attempts:sleep(15)
    raise RuntimeError('OTC committed but website has not published matching bytes')
if __name__=='__main__':
    print('OTC_PAGES_VERIFIED',verify(latest,fetch_hash,trigger_pages,os.environ.get('EXPECTED_DATE','').strip()))

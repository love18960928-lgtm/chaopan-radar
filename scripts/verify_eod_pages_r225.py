#!/usr/bin/env python3
"""Verify committed EOD payloads against Pages; no writes to market data."""
import datetime as dt
import hashlib
import json
import os
import subprocess
import time
import urllib.request
import urllib.error

SITE = 'https://love18960928-lgtm.github.io/chaopan-radar/'
PATHS = ('data/radar.json', 'data/universe.json', 'data/stock-lookup/index.json',
         *(f'data/stock-lookup/{n}.json' for n in range(10)),
         'three-low-data.json', 'three-low-price-context.json',
         'three-low-volume-context.json', 'ma240-three-low-context.json')
OPTIONAL = 'data/market-intel.json'
MAX_BYTES = 100_000_000


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def manifest(read, exists):
    paths = (*PATHS, OPTIONAL) if exists(OPTIONAL) else PATHS
    expected = {p: sha(read(p)) for p in paths}
    return expected


def fetch_hash(path, timeout=20):
    req = urllib.request.Request(SITE+path+'?r225p='+str(time.time_ns()),
                                 headers={'Cache-Control':'no-cache','User-Agent':'Chaopan-R225'})
    h = hashlib.sha256(); n = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        while True:
            chunk = resp.read(1024*1024)
            if not chunk: break
            n += len(chunk)
            if n > MAX_BYTES: raise ValueError('payload too large')
            h.update(chunk)
    return h.hexdigest()


def check(expected, fetch=fetch_hash):
    # A small index is checked first; do not repeatedly download a stale 60MB universe.
    order = ['data/stock-lookup/index.json', *(p for p in expected if p != 'data/stock-lookup/index.json')]
    for path in order:
        try:
            if fetch(path) != expected[path]: return False, path
        except (OSError, ValueError): return False, path
    return True, None


def verify(expected, fetch, trigger, latest, *, attempts=12, sleep=time.sleep):
    if latest() != expected:
        raise RuntimeError('EOD inputs changed before Pages verification; run again')
    requested = False
    for i in range(attempts):
        ok, bad = check(expected, fetch)
        if ok:
            # If another writer changed the relevant payload during validation,
            # do not certify the now-obsolete snapshot.
            if latest() != expected: raise RuntimeError('EOD inputs changed during Pages verification; run again')
            return
        print('EOD_PAGES_PENDING', bad, flush=True)
        if not requested:
            if latest() != expected:
                raise RuntimeError('EOD inputs changed before Pages build request; run again')
            trigger(); requested = True
        if i+1 < attempts: sleep(15)
    raise RuntimeError('EOD committed but Pages does not yet match; retry from current main')


def git(*args):
    return subprocess.check_output(['git', *args])


def ref_manifest(ref):
    names=set(git('ls-tree','-r','--name-only',ref).decode().splitlines())
    return manifest(lambda p: git('show',ref+':'+p), names.__contains__)


def current_manifest():
    git('fetch','--no-tags','origin','+refs/heads/main:refs/remotes/origin/main')
    ref=git('rev-parse','origin/main').decode().strip()
    return ref_manifest(ref)


def snapshot_day(ref):
    radar=json.loads(git('show',ref+':data/radar.json'))
    universe=json.loads(git('show',ref+':data/universe.json'))
    day=radar.get('asOf')
    if not isinstance(day,str) or dt.date.fromisoformat(day).isoformat()!=day or universe.get('asOf')!=day:
        raise ValueError('Invalid or mismatched EOD snapshot date')
    now=dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    if day>now.date().isoformat(): raise ValueError('Future EOD snapshot date')
    return day


def trigger_pages():
    url=os.environ['GITHUB_API_URL']+'/repos/'+os.environ['GITHUB_REPOSITORY']+'/pages/builds'
    req=urllib.request.Request(url,data=b'',method='POST',headers={
        'Authorization':'Bearer '+os.environ['GH_TOKEN'], 'Accept':'application/vnd.github+json',
        'X-GitHub-Api-Version':'2022-11-28','User-Agent':'Chaopan-R225'})
    try:
        with urllib.request.urlopen(req,timeout=20) as resp: print('EOD_PAGES_BUILD',resp.status,flush=True)
    except (OSError, ValueError) as exc:
        print('::warning::Pages build request failed: '+type(exc).__name__,flush=True)


def main():
    # HEAD is the commit produced by this run (including any safe rebase),
    # not whatever a different updater has published in the meantime.
    ref=git('rev-parse','HEAD').decode().strip()
    expected=ref_manifest(ref)
    day=snapshot_day(ref)
    verify(expected,fetch_hash,trigger_pages,current_manifest)
    print('EOD_PAGES_VERIFIED',day,len(expected),'files',flush=True)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f:
            f.write(f'\n盤後 Pages 發布驗證：行情日期 {day}，{len(expected)} 個檔案與本次提交逐檔 SHA-256 一致。此結果不代表已有今日行情。\n')

if __name__=='__main__': main()

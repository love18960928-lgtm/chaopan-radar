#!/usr/bin/env python3
"""Collect TWSE official TAIEX daily OHLC and (optional) TWSE market volume.

Run from repository root; emits data/taiex-daily.json. Does not modify radar,
market-intel or any automatic-trading eligibility flags. Fails closed on missing
historical months instead of inventing bars or forward-filling days.
"""
import datetime as dt
import json
import math
import os
from pathlib import Path
import random
import time
from urllib.error import URLError, HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE='https://www.twse.com.tw/rwd/zh/'
BACKUP='https://www.twse.com.tw/'
# TWSE's main historical TAIEX page uses the TAIEX endpoint; retain legacy
# indicesReport as a second official route when the current path is unavailable.
INDEX_PATHS=('TAIEX/MI_5MINS_HIST','indicesReport/MI_5MINS_HIST')

def roc_date(raw):
    parts=str(raw).strip().replace('-', '/').split('/')
    if len(parts)==3:
        y,m,d=map(int,parts); return dt.date(y+1911 if y<1911 else y,m,d).isoformat()
    value=str(raw).strip().replace('/', '').replace('-', '')
    if not value.isdigit() or len(value) not in (7,8):
        raise ValueError('Invalid ROC date '+str(raw))
    if len(value)==7:
        year=int(value[:3])+1911
        month=int(value[3:5]);day=int(value[5:7])
    else:
        year=int(value[:4]);month=int(value[4:6]);day=int(value[6:8])
    return dt.date(year,month,day).isoformat()

def num(v):
    if v is None or str(v).strip() in ('','--','-','N/A'):return None
    f=float(str(v).replace(',',''))
    if not (0<=f<1e16):return None
    return f

def monthly(month, report):
    params=urlencode({'date':month.strftime('%Y%m01'),'response':'json'})
    paths=INDEX_PATHS if report in INDEX_PATHS else (report,)
    errors=[]
    # Prefer the live TWSE rwd/zh/TAIEX route for the OHLC report.
    for path in paths:
        for root in (BASE,BACKUP):
            url=root+path+'?'+params
            for attempt in (0,1):
                try:
                    req=Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; ChaopanRadar-EOD/1.1)', 'Accept':'application/json'})
                    with urlopen(req,timeout=20) as resp:
                        raw=json.load(resp)
                    if not isinstance(raw,dict):
                        raise ValueError('TWSE response is not an object')
                    rows=raw.get('data') or []
                    if isinstance(rows,list) and rows and isinstance(rows[0],list):
                        # Validate the returned month before accepting an endpoint.
                        # Otherwise a cached or misrouted response blocks all backups.
                        if path in INDEX_PATHS:
                            parse_month_ohlc(rows,month)
                            monthly.last_index_path=path
                        else:
                            prefix=month.strftime('%Y-%m')
                            if any(not isinstance(r,list) or not r or not roc_date(r[0]).startswith(prefix) for r in rows):
                                raise ValueError('Wrong-month volume report: '+prefix)
                        return rows
                    errors.append(f'{url}: {raw.get("stat") or "missing rows"}')
                    break
                except (URLError,HTTPError,TimeoutError,ValueError,TypeError,KeyError) as exc:
                    errors.append(f'{url}: {str(exc)[:65]}')
                    if attempt==0:time.sleep(.5)
    raise RuntimeError('TWSE historical data unavailable: '+ '; '.join(errors[-5:]))

HISTORY_LIMIT=20000
DEFAULT_HISTORY_MONTHS=16
MAX_HISTORY_MONTHS=60
MIN_HISTORY=260

def months_back(today,count=16):
    out=[]
    y,m=today.year,today.month
    for _ in range(count):
        out.append(dt.date(y,m,1))
        m-=1
        if m==0:m=12;y-=1
    return list(reversed(out))

def parse_ohlc(rows):
    bars={}
    for row in rows:
        if not isinstance(row,list) or len(row)<5:continue
        day=roc_date(row[0]); vals=[num(x) for x in row[1:5]]
        if any(v is None or v<=0 for v in vals):continue
        o,h,l,c=vals
        if h<max(o,c) or l>min(o,c) or l>h:raise ValueError('TWSE OHLC invalid '+day)
        if day in bars and bars[day]!=[o,h,l,c]:raise ValueError('TWSE duplicate mismatch '+day)
        bars[day]=[o,h,l,c]
    return bars

def parse_month_ohlc(rows, month):
    prefix = month.strftime('%Y-%m')
    # A successful monthly response must not silently discard malformed rows.
    # Otherwise a truncated month can be counted as a complete backfill.
    if not isinstance(rows, list) or not rows:
        raise ValueError('Empty or wrong-month OHLC: '+prefix)
    seen = set()
    for row in rows:
        if not isinstance(row, list) or len(row) < 5:
            raise ValueError('Incomplete OHLC row: '+prefix)
        day = roc_date(row[0])
        if not day.startswith(prefix):
            raise ValueError('Empty or wrong-month OHLC: '+prefix)
        if day in seen:
            raise ValueError('Duplicate monthly OHLC date: '+day)
        seen.add(day)
        vals = [num(x) for x in row[1:5]]
        if any(v is None or v <= 0 for v in vals):
            raise ValueError('Missing or invalid OHLC: '+day)
    return parse_ohlc(rows)

def preserve_verified_overlap(previous, incoming):
    """Do not silently revise verified prices or erase verified volume."""
    result = dict(incoming)
    for day in previous.keys() & incoming.keys():
        old, new = previous[day], incoming[day]
        if old[1:5] != new[1:5]:
            raise ValueError('Historical OHLC conflict; manual verification required: '+day)
        if new[5] is None and old[5] is not None:
            result[day] = [*new[:5], old[5]]
    return result

def parse_volume(rows,index_closes):
    volumes={}
    for row in rows:
        if not isinstance(row,list) or len(row)<5:continue
        day=roc_date(row[0]);v=num(row[1]);idx=num(row[4]);cl=index_closes.get(day)
        # FMTQIK includes TAIEX closing index in column 5; verify cross-report.
        if v is not None and cl is not None and idx is not None and abs(idx-cl)<0.06:
            volumes[day]=int(v)
    return volumes

def produce(today=None,fetcher=monthly,history_months=DEFAULT_HISTORY_MONTHS):
    if type(history_months) is not int or not DEFAULT_HISTORY_MONTHS<=history_months<=MAX_HISTORY_MONTHS:
        raise ValueError("history_months must be an integer from 16 to 60")
    today=today or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    price={};market_vol={};processed=[];failures=[];price_paths=[]
    for month in months_back(today,history_months):
        try:
            part=parse_month_ohlc(fetcher(month,'TAIEX/MI_5MINS_HIST'),month)
            price_paths.append(getattr(fetcher,'last_index_path','TAIEX/MI_5MINS_HIST'))
            price.update(part);processed.append(month.strftime('%Y-%m'))
        except Exception as exc:
            failures.append(str(exc)[:180]);continue
        try:
            volume_rows=fetcher(month,'exchangeReport/FMTQIK')
            market_vol.update(parse_volume(volume_rows,{d:row[3] for d,row in part.items()}))
        except Exception:
            pass  # volume is optional. Never fabricate it.
    if len(price)<45:raise RuntimeError(f'Only {len(price)} official TAIEX OHLC bars available, 45 required; {failures[:3]}')
    sorted_dates=sorted(d for d in price if d<=today.isoformat())
    bars=[[d,*price[d],market_vol.get(d)] for d in sorted_dates[-HISTORY_LIMIT:]]
    if len(bars)<45:raise RuntimeError('Fewer than 45 non-future index bars')
    last=bars[-1][0]
    # Conservative freshness guard: stale collectors may preserve a visible
    # historical graph, but must not claim today's same-day market validation.
    if (today-dt.date.fromisoformat(last)).days>7:
        raise RuntimeError('Official index source is over 7 calendar days old; refusing overwrite')
    return {'schema':'chaopan-taiex-daily-v1',
            'source':'TWSE/'+('TAIEX/MI_5MINS_HIST' if 'TAIEX/MI_5MINS_HIST' in price_paths else 'indicesReport/MI_5MINS_HIST'),
            'volumeSource':'TWSE/exchangeReport/FMTQIK (aligned where verified)',
            'asOf':last, 'generatedAt':dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
            'bars':bars,'months':processed,'missingMonths':failures}

def verified_rows(obj, today):
    if obj.get('schema') != 'chaopan-taiex-daily-v1' or obj.get('source') not in tuple('TWSE/'+p for p in INDEX_PATHS):
        raise ValueError('Unverified index schema/source')
    rows={}; last=''
    for b in obj['bars']:
        d,o,h,l,c,v=b
        if dt.date.fromisoformat(d).isoformat()!=d or d<=last or d>today.isoformat():
            raise ValueError('Invalid index date sequence')
        if not all(type(x) in (int,float) and math.isfinite(x) and x>0 for x in (o,h,l,c)) or h<max(o,c) or l>min(o,c):
            raise ValueError('Invalid index OHLC')
        if v is not None and (type(v) not in (int,float) or not math.isfinite(v) or v<0):
            raise ValueError('Invalid index volume')
        rows[d]=b; last=d
    if len(rows)<45 or last!=obj['asOf']:
        raise ValueError('Invalid index history')
    return rows

def protect_manual_refresh(old, incoming, today):
    previous=verified_rows(old,today); fresh=verified_rows(incoming,today)
    if max(fresh)<max(previous):
        raise ValueError('Older index snapshot; existing history preserved')
    # A rolling limit may discard old dates, but only after a complete fetch.
    # Never silently replace a known historical date with a gap.
    merged=preserve_verified_overlap(previous,fresh)
    all_days=sorted(set(previous)|set(fresh))[-HISTORY_LIMIT:]
    if any(d not in fresh for d in all_days if d>=min(fresh)):
        raise ValueError('Incomplete index refresh; existing history preserved')
    return {**old,**incoming,"bars":[({**previous,**merged})[d] for d in all_days]}

def expand_history(old, today, history_months, fetcher=monthly, minimum=None):
    """Explicit historical expansion; fail closed on any missing month or overlap.

    The date set is only a market-session reference, not proof of individual
    stock trading or of independent exchange holiday-calendar coverage.
    """
    full=produce(today=today,fetcher=fetcher,history_months=history_months)
    expected=[m.strftime('%Y-%m') for m in months_back(today,history_months)]
    if full.get('missingMonths')!=[] or full.get('months')!=expected:
        raise ValueError('Incomplete historical months; existing history preserved')
    fresh=verified_rows(full,today)
    if minimum is not None and minimum not in fresh:
        raise ValueError('Required index date missing; existing history preserved')
    if old:
        previous=verified_rows(old,today)
        if max(fresh)<max(previous) or not previous.keys() & fresh.keys():
            raise ValueError('Older or non-overlapping expansion; existing history preserved')
        if min(previous)<min(fresh) and old.get('missingMonths')!=[]:
            raise ValueError('Unverified older history; request a wider expansion')
        if any(d not in fresh for d in previous if d>=min(fresh)):
            raise ValueError('Incomplete historical overlap; existing history preserved')
        fresh={**previous,**preserve_verified_overlap(previous,fresh)}
    out=dict(full,bars=[fresh[d] for d in sorted(fresh)[-HISTORY_LIMIT:]])
    verified_rows(out,today)
    return out

def main():
    today=dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    obj=produce(today=today)
    path=Path('data/taiex-daily.json');path.parent.mkdir(exist_ok=True,parents=True)
    verified_rows(obj,today)
    if path.exists():
        obj=protect_manual_refresh(json.loads(path.read_text(encoding='utf-8')),obj,today)
    tmp=path.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    os.replace(tmp,path)
    print('TWSE TAIEX official OHLC:',obj['asOf'],len(obj['bars']),'bars',sum(b[5] is not None for b in obj['bars']),'volume matches')
if __name__=='__main__':main()

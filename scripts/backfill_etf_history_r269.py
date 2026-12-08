#!/usr/bin/env python3
"""Manual historical ETF backfill; only extend verified existing raw daily bars.
Never replace a latest quote, distributions or NAV; conflicting overlap aborts.
"""
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
from update_etf_daily import build_one, get_json, VALID_CODE


def checked_bars(row, today):
    bars=row['bars']; days=[]
    if not bars or row['barCount']!=len(bars): raise ValueError('empty or inconsistent history')
    for b in bars:
        d,o,h,l,c,v=b
        if dt.date.fromisoformat(d).isoformat()!=d or d>today.isoformat(): raise ValueError('invalid/future bar date')
        if not all(type(x) in (int,float) and math.isfinite(x) for x in b[1:]) or min(o,h,l,c)<=0 or h<max(o,c,l) or l>min(o,c,h) or v<0 or int(v)!=v: raise ValueError('invalid OHLCV')
        days.append(d)
    if days!=sorted(set(days)) or row['latestDate']!=days[-1] or row['close']!=bars[-1][4]: raise ValueError('inconsistent history dates/close')
    return {b[0]:b for b in bars}


def extend(doc,code,months,offset,today,fetch=get_json,delay=.9):
    if not VALID_CODE.fullmatch(code) or not 1<=months<=12 or not 0<=offset<=120: raise ValueError('code/months/offset invalid')
    if doc.get('schema')!=1 or doc.get('kind')!='etf-official-eod': raise ValueError('ETF schema mismatch')
    rows=doc['rows']; codes=[r['code'] for r in rows]
    if len(codes)!=len(set(codes)) or code not in codes or doc['asOf']!=max(r['latestDate'] for r in rows): raise ValueError('ETF codes/asOf invalid')
    i=codes.index(code); old=rows[i]; prev=checked_bars(old,today)
    new, errors=build_one(code,months,today,delay,fetch,offset)
    if errors: raise ValueError('historical fetch incomplete; original preserved: '+'; '.join(errors))
    if new is None: return doc,0
    fresh=checked_bars(new,today)
    # No change to an existing or latest official bar without a separate audit.
    for d in prev.keys() & fresh.keys():
        if prev[d]!=fresh[d]: raise ValueError('overlap conflict: '+d)
    added={d:b for d,b in fresh.items() if d not in prev and d<old['latestDate']}
    if not added: return doc,0
    merged={**prev,**added}; row=dict(old,bars=[merged[d] for d in sorted(merged)],barCount=len(merged))
    checked_bars(row,today)
    newrows=list(rows);newrows[i]=row
    return dict(doc,rows=newrows),len(added)


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--code',required=True);p.add_argument('--months',type=int,default=6);p.add_argument('--offset',type=int,default=6);p.add_argument('--file',default='data/etf-daily.json');p.add_argument('--watchlist',default='data/etf-watchlist.json');a=p.parse_args()
    if a.code not in json.loads(Path(a.watchlist).read_text(encoding='utf-8'))['codes']:p.error('code not in ETF watchlist')
    path=Path(a.file); doc=json.loads(path.read_text(encoding='utf-8')); today=dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    result,n=extend(doc,a.code,a.months,a.offset,today)
    if n:
        temp=path.with_suffix('.r269.tmp');temp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');os.replace(temp,path)
    print(f'ETF {a.code}: added {n} historical sessions; latest date unchanged {doc["asOf"]}')

if __name__=='__main__':main()

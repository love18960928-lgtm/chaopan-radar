#!/usr/bin/env python3
"""Build an independent, EOD-only TWSE ETF OHLCV feed for CHAOPAN RADAR.

Do not mix ETF bars into stock breakout/risk files.  This module works with
Python stdlib, never makes an intraday quote or modelled trading recommendation.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import logging
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LOG = logging.getLogger('etf_eod')
SOURCE = 'TWSE STOCK_DAY official monthly EOD'
API = 'https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY'
URL_TPL = API + '?date={month}01&stockNo={code}&response=json'
VALID_CODE = re.compile(r'^0[0-9]{3,5}[A-Z]?$')
NUM = re.compile(r'^[+-]?[\d,]+(?:\.\d+)?$')
DATE = re.compile(r'^\d{2,3}/\d{1,2}/\d{1,2}$')
FIELDS = {'date':'日期','volume':'成交股數','open':'開盤價','high':'最高價','low':'最低價','close':'收盤價','delta':'漲跌價差'}


def num(value):
    v=str('' if value is None else value).strip().replace(' ', '').replace('＋','+').replace('－','-')
    if not NUM.fullmatch(v):return None
    return float(v.replace(',',''))


def roc_iso(value):
    if not DATE.fullmatch(str(value).strip()):return None
    try:
        y,m,d=(int(x) for x in str(value).split('/'))
        x=dt.date(y+1911,m,d)
    except (ValueError,TypeError):return None
    return x.isoformat()


def field_indexes(fields):
    norm=[str(x).replace(' ','').replace('（','(').replace('）',')') for x in fields]
    found={}
    for key,zh in FIELDS.items():
        hits=[i for i,f in enumerate(norm) if zh in f]
        if hits:found[key]=hits[0]
    if any(k not in found for k in ('date','volume','open','high','low','close')):
        raise ValueError('TWSE fields missing OHLCV columns: '+str(fields))
    return found


def parse_month(doc,code,expected_month=None):
    if not isinstance(doc,dict):raise ValueError('TWSE response must be JSON object')
    stat=str(doc.get('stat',''))
    if stat!='OK':
        if not doc.get('data') and ('很抱歉' in stat or '沒有' in stat or '查無' in stat or '無符合' in stat):return []
        raise ValueError('TWSE STOCK_DAY stat not OK: '+repr(stat)[:140])
    title=str(doc.get('title',''))
    if title and code not in title:raise ValueError('TWSE title code mismatch: '+title[:100])
    if not isinstance(doc.get('fields'),list) or not isinstance(doc.get('data'),list):raise ValueError('TWSE columns/data missing')
    cols=field_indexes(doc['fields']);parsed=[]
    for row in doc['data']:
        if not isinstance(row,list) or max(cols.values())>=len(row):continue
        day=roc_iso(row[cols['date']]);vals={k:num(row[i]) for k,i in cols.items() if k!='date'}
        if not day or any(vals.get(k) is None for k in ('open','high','low','close','volume')):continue
        o,h,l,c,v=(vals[k] for k in ('open','high','low','close','volume'))
        if min(o,h,l,c)<=0 or v<0 or h<max(o,c,l) or l>min(o,c,h):continue
        # Source values are *shares*, not exchange lots.
        rec={'date':day,'open':o,'high':h,'low':l,'close':c,'volumeShares':int(v)}
        if vals.get('delta') is not None:rec['changeAmount']=vals['delta']
        if 'delta' in cols and str(row[cols['delta']]).strip().upper().startswith('X'):
            rec.pop('changeAmount',None)
            rec['changeReferenceStatus']='exDistributionUnverified'
        parsed.append(rec)
    if doc.get('data') and not parsed:raise ValueError('Official response had records, but no valid price rows')
    if expected_month is not None and any(r['date'][:7].replace('-','')!=expected_month for r in parsed):
        raise ValueError('TWSE response month mismatch: '+expected_month)
    if len({r['date'] for r in parsed})!=len(parsed):
        raise ValueError('TWSE duplicate trading date')
    return parsed


def get_json(url,timeout=20,retries=2,opener=urlopen):
    err=None
    for attempt in range(retries+1):
        try:
            req=Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; ChaopanRadar-ETF-EOD/1.0)','Accept':'application/json','Referer':'https://www.twse.com.tw/'})
            with opener(req,timeout=timeout) as response:
                body=response.read(8_000_000)
                return json.loads(body.decode('utf-8-sig'))
        except (HTTPError, URLError, TimeoutError, ConnectionError, OSError, UnicodeError, json.JSONDecodeError) as e:
            err=e
            if attempt<retries:time.sleep(1+attempt*2)
    raise RuntimeError(f'fetch failed: {url}: {err}')


def month_starts(now,months,offset=0):
    y,m=now.year,now.month
    for k in range(months):
        mm=m-k-offset
        yield f'{y+(mm-1)//12:04d}{(mm-1)%12+1:02d}'


def build_one(code,months,now,delay=0.7,fetch=get_json,offset=0):
    by_day={};fail=[];matched_name=None
    for month in month_starts(now,months,offset):
        url=URL_TPL.format(month=month,code=code)
        try:
            doc=fetch(url)
            records=parse_month(doc,code,month)
            title=str(doc.get('title',''))
            if title:
                match=re.search(r'\b'+re.escape(code)+r'\s+(.+?)\s+各日成交',title)
                if match:matched_name=match.group(1).strip()
            for rec in records:
                if rec['date']<=now.isoformat():by_day[rec['date']]=rec
        except Exception as e:
            fail.append(f'{month}: {str(e)[:110]}');LOG.warning('%s %s: %s',code,month,e)
        if delay>0:time.sleep(delay)
    bars=[by_day[d] for d in sorted(by_day)]
    if not bars:return None,fail
    latest=bars[-1];change=latest.get('changeAmount')
    # An absent delta or X marker cannot establish the ex-distribution reference price.
    previous=latest['close']-change if change is not None else None
    pct=100*change/previous if previous and previous>0 else None
    return {'code':code,'name':matched_name or code,'market':'上市','assetType':'ETF','source':SOURCE,
      'sourceUrl':URL_TPL.format(month=latest['date'][:7].replace('-',''),code=code),
      'latestDate':latest['date'],'close':latest['close'],'changeAmount':change,
      'changePct':round(pct,4) if pct is not None else None,'bars':[[b[k] for k in ('date','open','high','low','close','volumeShares')] for b in bars],
      'barCount':len(bars),'dataQuality':'verified_ohlcv' if len(bars)>=20 else 'short_history',
      'nav':None,'premiumDiscountPct':None,'dividends':None,'institutional':None},fail


def make_payload(codes,months,now,delay,fetch):
    rows=[];warnings=[]
    for code in codes:
        row,errors=build_one(code,months,now,delay,fetch)
        if row:
            rows.append(row)
            if row.get('changePct') is None:warnings.append(code+' 官方漲跌參考價未核對')
            if row.get('dividends') is None:warnings.append(code+' 配息資料待核對')
        else:warnings.append(code+' 官方歷史K線未取得')
        if errors:warnings.append(code+' 部分月份無法取得，已保留有驗證的K線')
    if not rows:raise RuntimeError('沒有任何 ETF 取得官方日K，不發布空資料取代舊資料')
    as_of=max(row['latestDate'] for row in rows)
    return {'schema':1,'kind':'etf-official-eod','asOf':as_of,'source':SOURCE,
     'note':'ETF獨立行情；配息、法人、淨值未接入不填零。日K價為未還原歷史，不是報酬率。',
     'rows':rows,'warnings':warnings}


# R381. Historical extension is optional and independent of today's core quote.
def extend_etf_history(result,existing,calendar,now,fetch=None,batch=2):
    from backfill_etf_history_r269 import checked_bars
    if existing.get('schema')!=1 or existing.get('kind')!='etf-official-eod':return result
    if calendar.get('schema')!='chaopan-taiex-daily-v1' or calendar.get('missingMonths')!=[]:return result
    dates=[b[0] for b in calendar['bars']]
    if not dates or dates!=sorted(set(dates)) or dates[-1]!=calendar['asOf']:return result
    rows=result['rows'];current={x['code']:x for x in existing['rows']}
    if not rows or len(current)!=len(existing['rows']):return result
    if fetch is None:
        def fetch(url):return get_json(url,timeout=8,retries=0)
    out=list(rows);start=(now.toordinal()*2)%len(rows)
    for shift in range(min(batch,len(rows))):
        i=(start+shift)%len(rows);row=rows[i];code=row['code']
        try:
            if code not in current or not VALID_CODE.fullmatch(code):continue
            prior=checked_bars(current[code],now);fresh=checked_bars(row,now)
            if row['latestDate']<current[code]['latestDate']:continue
            overlap=prior.keys()&fresh.keys()
            if not overlap or any(prior[d]!=fresh[d] for d in overlap):continue
            merged={**prior,**fresh};first=min(merged)
            if len(merged)>=1200 or first not in dates:continue
            j=dates.index(first)
            if not j:continue
            target=dates[j-1][:7];anchor=dt.date.fromisoformat(target+'-01')
            offset=(now.year-anchor.year)*12+now.month-anchor.month
            if offset<1:continue
            expected=[d for d in dates[:j] if d.startswith(target)]
            historical,issues=build_one(code,1,now,0,fetch,offset)
            if issues or not historical:continue
            older=checked_bars(historical,now)
            if any(d[:7]!=target or d in merged and merged[d]!=b for d,b in older.items()):continue
            prefix=[b for d,b in older.items() if d<first]
            if not prefix or [b[0] for b in prefix]!=expected:continue
            if (dt.date.fromisoformat(first)-dt.date.fromisoformat(prefix[-1][0])).days>20:continue
            chain=prefix+[merged[first]]
            if any(abs(b[4]/a[4]-1)>.35 for a,b in zip(chain,chain[1:])):continue
            bars=prefix[-(1200-len(merged)):]+[merged[k] for k in sorted(merged)]
            candidate=dict(row,bars=bars,barCount=len(bars))
            checked_bars(candidate,now);out[i]=candidate
            print('R381 ETF history',code,target,len(bars))
        except Exception as exc:print('R381 ETF optional history pending',code,type(exc).__name__)
    return dict(result,rows=out)


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config',default='data/etf-watchlist.json')
    ap.add_argument('--output',default='data/etf-daily.json')
    ap.add_argument('--months',type=int,default=9)
    ap.add_argument('--delay',type=float,default=0.9)
    ap.add_argument('--today',help='YYYY-MM-DD for offline tests')
    args=ap.parse_args(argv)
    if not 1<=args.months<=18 or not 0<=args.delay<=10:ap.error('months 1..18; delay 0..10')
    now=dt.date.fromisoformat(args.today) if args.today else dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    codes=json.loads(Path(args.config).read_text(encoding='utf-8'))['codes']
    if not isinstance(codes,list) or not codes or any(not isinstance(c,str) or not VALID_CODE.fullmatch(c) for c in codes):
        raise ValueError('ETF watchlist codes invalid')
    result=make_payload(list(dict.fromkeys(codes)),args.months,now,args.delay,get_json)
    # Enabled only for the archive supplied to the existing EOD merge step.
    import os
    if os.environ.get('GITHUB_ACTIONS')=='true' and args.output=='/tmp/r188-etf-fetched.json' and not args.today:
        try:
            old=json.loads(Path('data/etf-daily.json').read_bytes())
            cal=json.loads(Path('data/taiex-daily.json').read_bytes())
            result=extend_etf_history(result,old,cal,now)
        except Exception as ex:print('R381 ETF history deferred',type(ex).__name__)
    dest=Path(args.output);dest.parent.mkdir(parents=True,exist_ok=True)
    temp=dest.with_suffix('.tmp')
    temp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    temp.replace(dest)
    print(f'ETF EOD asOf={result["asOf"]} rows={len(result["rows"])} warnings={len(result["warnings"])}')
    for row in result['rows']:print(f'  {row["code"]} {row["latestDate"]} {row["close"]} ({row["barCount"]}日K)')
    return 0

if __name__=='__main__':
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')
    sys.exit(main())

#!/usr/bin/env python3
"""Publish bounded, per-stock raw EOD history; never alter public ranking rows."""
import argparse
import datetime as dt
import json
import math
import re
import tempfile
from pathlib import Path

MARKETS={'上市':'twse','上櫃':'tpex'}
CODE=re.compile(r'[0-9A-Z]{2,10}\Z')

def iso(s):
    try:return isinstance(s,str) and dt.date.fromisoformat(s).isoformat()==s
    except (ValueError,TypeError):return False

def clean(bars, exact=False):
    if not isinstance(bars,list) or not bars:raise ValueError('missing bars')
    out=[]
    for b in bars:
        if not isinstance(b,list) or len(b)<6 or not iso(b[0]) or (out and b[0]<=out[-1][0]):raise ValueError('invalid date/order')
        vals=b[1:6]
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in vals):raise ValueError('invalid numeric value')
        o,h,l,c,v=vals
        if not (0<l<=min(o,c)<=max(o,c)<=h and v>=0):raise ValueError('invalid candle')
        out.append([b[0],float(o),float(h),float(l),float(c),float(v) if exact else round(v)])
    return out

def payload(row, stock, day):
    if row.get('date')!=day or row.get('market')!=stock.get('market') or row.get('code')!=stock.get('code'):raise ValueError('identity/date mismatch')
    exact=row.get('volumePrecision')=='decimalLots'
    base=clean(row.get('bars'),exact); bars=clean(stock.get('bars'),exact)[-1200:]
    if base[-1][0]!=day or bars[-1][0]!=day or base[-1][4]!=row.get('close'):raise ValueError('latest close mismatch')
    if len(bars)<len(base) or bars[-len(base):]!=base:raise ValueError('overlap mismatch')
    if len(bars)==len(base):return None
    return {'schema':'chaopan-stock-history-r271','asOf':day,'market':row['market'],'code':row['code'],'volumeUnit':'lots','priceBasis':'raw','bars':bars,**({'volumePrecision':'decimalLots'} if exact else {})}

# R381. Keep long display history separate from the collector's bounded strategy window.
def previous_history(path, p):
    if not path.is_file():return []
    try:
        old=json.loads(path.read_bytes())
        if any(old.get(k)!=p[k] for k in ('schema','market','code','volumeUnit','priceBasis')):return []
        old_exact=old.get('volumePrecision')=='decimalLots';new_exact=p.get('volumePrecision')=='decimalLots'
        oldbars=clean(old['bars'],old_exact); recent=p['bars']
        if oldbars[-1][0]!=old.get('asOf') or old['asOf']>p['asOf']:return []
        prefix=[b for b in oldbars if b[0]<recent[0][0]]
        common=oldbars[len(prefix):]
        compare=recent[:len(common)]
        if new_exact and not old_exact:compare=clean(compare)
        if not prefix or len(common)<20 or common!=compare:return []
        return prefix
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,OSError):return []

def older_sessions(root, by_market, day, fetch=None, batch=3):
    # A separate bounded historical read per market. Never use the latest-day fallback.
    import time, urllib.request, urllib.parse
    import collector
    calendar=json.loads((root/'data/taiex-daily.json').read_bytes())
    if calendar.get('schema')!='chaopan-taiex-daily-v1' or calendar.get('missingMonths')!=[]:return {}
    dates=[b[0] for b in calendar['bars']]
    if not dates or dates!=sorted(set(dates)) or not all(iso(d) for d in dates) or dates[-1]!=calendar['asOf']:return {}
    if not fetch:
        def fetch(market,d):
            if market=='上市':
                url='https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?'+urllib.parse.urlencode(dict(response='json',date=d.replace('-',''),type='ALLBUT0999'))
                parse=collector.parse_twse_rwd
            else:
                url='https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?'+urllib.parse.urlencode(dict(response='json',date=d.replace('-','/'),type='EW',order='0',sort='asc'))
                parse=collector.parse_otc_modern
            time.sleep(1)
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':collector.UA,'Accept':'application/json'}),timeout=7) as response:
                raw=response.read(6000001)
            if len(raw)>6000000:raise ValueError('oversized response')
            return parse(json.loads(raw.decode('utf-8-sig')),d)
    result={}
    for market,anchor in by_market.items():
        if anchor not in dates or anchor>=day:continue
        i=dates.index(anchor); blocks=[]
        for d in reversed(dates[max(0,i-batch):i]):
            try:
                got=fetch(market,d)
                if len(got)<collector.MARKET_MINIMUM[market]:raise ValueError('partial market')
                if any(r['bar'][0]!=d or r['market']!=market or r['code']!=k for k,r in got.items()):raise ValueError('wrong date or market')
                blocks.append(got)
            except Exception as e:
                print('R381 stock optional history pending',market,d,type(e).__name__,flush=True);break
        result[market]=(anchor,blocks)
    return result

def extend_one(p, path, row, older):
    base=p['bars']; prefix=previous_history(path,p)
    bars=(prefix+base)[-1200:]
    anchor,blocks=older.get(p['market'],('',[]))
    n=0
    if bars[0][0]==anchor:
        for batch in blocks:
            if len(bars)>=1200:break
            item=batch.get(p['code'])
            if not item or not item.get('name') or item['name']!=row.get('name'):break
            try:b=clean([item['bar']],p.get('volumePrecision')=='decimalLots')[0]
            except (TypeError,ValueError,KeyError,IndexError):break
            gap=(dt.date.fromisoformat(bars[0][0])-dt.date.fromisoformat(b[0])).days
            if not 0<gap<=20 or abs(bars[0][4]/b[4]-1)>.35:break
            bars.insert(0,b);n+=1
    return dict(p,bars=bars,**({'legacyPrefixVolumeMayBeRounded':True} if prefix and p.get('volumePrecision')=='decimalLots' else {})),n


def build(root,scheduled=False):
    root=Path(root); uni=json.loads((root/'data/universe.json').read_text()); history=json.loads((root/'storage/history.json').read_text());day=uni.get('asOf')
    if not iso(day) or any((uni.get('marketAsOf') or {}).get(m)!=day for m in MARKETS):raise ValueError('universe session mismatch')
    rows=uni.get('rows');stocks=history.get('stocks')
    if not isinstance(rows,list) or len(rows)<500 or uni.get('coverage')!=len(rows) or not isinstance(stocks,list):raise ValueError('incomplete universe/history')
    index={}
    for s in stocks:
        key=(s.get('market'),s.get('code'))
        if key in index:raise ValueError('duplicate history identity')
        index[key]=s
    target=root/'data/stock-history';target.mkdir(parents=True,exist_ok=True)
    older={};added=0
    if scheduled:
        try:
            from collections import Counter
            starts={k:Counter() for k in MARKETS}
            for path in target.glob('*.json'):
                if path.name=='report.json':continue
                try:
                    prev=json.loads(path.read_bytes());bars=prev['bars'];market=prev['market']
                    if market in starts and 260<=len(bars)<1200 and iso(bars[0][0]) and prev['asOf']<=day:
                        starts[market][bars[0][0]]+=1
                except (ValueError,KeyError,IndexError,TypeError,OSError):continue
            anchors={m:hist.most_common(1)[0][0] for m,hist in starts.items() if hist and hist.most_common(1)[0][1]>=20}
            older=older_sessions(root,anchors,day)
        except Exception as ex:print('R381 stock history deferred',type(ex).__name__)
    seen=set(); counts={'published':0,'no_extra':0,'rejected':0}; rejected=[]
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        temp=Path(tmp)
        for r in rows:
            market,code=r.get('market'),r.get('code');key=(market,code)
            if market not in MARKETS or not isinstance(code,str) or not CODE.fullmatch(code) or key in seen:raise ValueError('invalid/duplicate universe identity')
            seen.add(key)
            try:p=payload(r,index[key],day)
            except (ValueError,KeyError) as e:
                counts['rejected']+=1;rejected.append({'market':market,'code':code,'reason':str(e)});continue
            if p is None:counts['no_extra']+=1;continue
            p,n=extend_one(p,target/f'{MARKETS[market]}-{code}.json',r,older);added+=n
            (temp/f'{MARKETS[market]}-{code}.json').write_text(json.dumps(p,separators=(',',':'),ensure_ascii=False,allow_nan=False),encoding='utf-8');counts['published']+=1
        report={'schema':'chaopan-stock-history-report-r271','asOf':day,**counts,'rejectedRows':rejected}
        if scheduled:
            report['extraHistoryBars']=added
            report['olderTradingDays']={m:len(v[1]) for m,v in older.items()}
        (temp/'report.json').write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
        # Generated files only: remove stale, now-ineligible files from prior publication.
        names={p.name for p in temp.iterdir()}
        for p in temp.iterdir():p.replace(target/p.name)
        for p in target.iterdir():
            if p.is_file() and re.fullmatch(r'(?:twse|tpex)-[0-9A-Z]{2,10}\.json',p.name) and p.name not in names:p.unlink()
    return report

if __name__=='__main__':
    import os
    ap=argparse.ArgumentParser();ap.add_argument('--root',default='.');args=ap.parse_args();r=build(args.root,scheduled=os.environ.get('GITHUB_ACTIONS')=='true');print({k:v for k,v in r.items() if k!='rejectedRows'})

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

def clean(bars):
    if not isinstance(bars,list) or not bars:raise ValueError('missing bars')
    out=[]
    for b in bars:
        if not isinstance(b,list) or len(b)<6 or not iso(b[0]) or (out and b[0]<=out[-1][0]):raise ValueError('invalid date/order')
        vals=b[1:6]
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in vals):raise ValueError('invalid numeric value')
        o,h,l,c,v=vals
        if not (0<l<=min(o,c)<=max(o,c)<=h and v>=0):raise ValueError('invalid candle')
        out.append([b[0],float(o),float(h),float(l),float(c),round(v)])
    return out

def payload(row, stock, day):
    if row.get('date')!=day or row.get('market')!=stock.get('market') or row.get('code')!=stock.get('code'):raise ValueError('identity/date mismatch')
    base=clean(row.get('bars')); bars=clean(stock.get('bars'))[-1200:]
    if base[-1][0]!=day or bars[-1][0]!=day or base[-1][4]!=row.get('close'):raise ValueError('latest close mismatch')
    if len(bars)<len(base) or bars[-len(base):]!=base:raise ValueError('overlap mismatch')
    if len(bars)==len(base):return None
    return {'schema':'chaopan-stock-history-r271','asOf':day,'market':row['market'],'code':row['code'],'volumeUnit':'lots','priceBasis':'raw','bars':bars}

def build(root):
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
            (temp/f'{MARKETS[market]}-{code}.json').write_text(json.dumps(p,separators=(',',':'),ensure_ascii=False,allow_nan=False),encoding='utf-8');counts['published']+=1
        report={'schema':'chaopan-stock-history-report-r271','asOf':day,**counts,'rejectedRows':rejected}
        (temp/'report.json').write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
        # Generated files only: remove stale, now-ineligible files from prior publication.
        names={p.name for p in temp.iterdir()}
        for p in temp.iterdir():p.replace(target/p.name)
        for p in target.iterdir():
            if p.is_file() and re.fullmatch(r'(?:twse|tpex)-[0-9A-Z]{2,10}\.json',p.name) and p.name not in names:p.unlink()
    return report

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--root',default='.');args=ap.parse_args();r=build(args.root);print({k:v for k,v in r.items() if k!='rejectedRows'})

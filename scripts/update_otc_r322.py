import json, math, datetime as dt, pathlib, urllib.request, os
BASE='https://www.tpex.org.tw/openapi/v1/'
def fetch(name):
    with urllib.request.urlopen(urllib.request.Request(BASE+name,headers={'User-Agent':'Mozilla/5.0'}),timeout=40) as r: return json.load(r)
def date(v):
    s=str(v).replace('/','').replace('-',''); y=int(s[:-4]); return dt.date(y+1911 if y<1911 else y,int(s[-4:-2]),int(s[-2:])).isoformat()
def num(v):
    n=float(str(v).replace(',','')); 
    if not math.isfinite(n): raise ValueError('nonfinite number')
    return n
def parse(rows):
    out={}
    for r in rows:
        d=date(r['Date']); o,h,l,c=map(num,[r['Open'],r['High'],r['Low'],r['Close']]);
        if not (0<l<=min(o,c)<=max(o,c)<=h): raise ValueError('invalid OHLC '+d)
        b=[d,o,h,l,c,None]
        if d in out and out[d]!=b: raise ValueError('conflicting duplicate '+d)
        out[d]=b
    if not out: raise ValueError('empty feed')
    return sorted(out.values())
def merge(old, fresh):
    merged={}
    for b in old:
        if len(b)!=6 or date(b[0])!=b[0]: raise ValueError('invalid stored bar')
        o,h,l,c=map(num,b[1:5])
        if not (0<l<=min(o,c)<=max(o,c)<=h): raise ValueError('invalid stored OHLC')
        if b[5] is not None and num(b[5])<0: raise ValueError('invalid volume')
        if b[0] in merged: raise ValueError('duplicate stored date')
        merged[b[0]]=list(b)
    for b in fresh:
        prior=merged.get(b[0])
        b=list(b)
        if prior and b[5] is None: b[5]=prior[5]
        merged[b[0]]=b
    return sorted(merged.values())
def history_month(year, month):
    from urllib.parse import urlencode
    # Discover the official page action rather than assuming an endpoint.
    import re
    page='https://www.tpex.org.tw/zh-tw/indices/stock-index/industrial/inxh.html'
    with urllib.request.urlopen(urllib.request.Request(page,headers={'User-Agent':'Mozilla/5.0'}),timeout=15) as r:
        html=r.read().decode('utf-8')
    action=re.search(r"action\s*:\s*['\"]([A-Za-z0-9/_-]+)['\"]",html)
    if not action: raise ValueError('Official page action not found')
    url='https://www.tpex.org.tw/www/zh-tw/'+action.group(1)+'?'+urlencode({'date':f'{year}/{month:02d}/01','response':'json'})
    print('History endpoint:',url,flush=True)
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':page}),timeout=20) as r: obj=json.load(r)
    return parse_history(obj,year,month)
def parse_history(obj,year,month):
    aliases=[('日期','Date'),('開盤','開市','Open'),('最高','High'),('最低','Low'),('收盤','收市','Close')]
    if obj.get('stat','ok').lower()!='ok': raise ValueError('history status: '+str(obj.get('stat')))
    for table in obj.get('tables',[]) or [obj]:
        fields=table.get('fields',[])
        indices=[]
        for names in aliases:
            matches=[i for i,f in enumerate(fields) if any(n in str(f).replace(' ','').replace('　','') for n in names)]
            if len(matches)!=1: break
            indices.append(matches[0])
        if len(indices)!=5: continue
        rows=[dict(zip(('Date','Open','High','Low','Close'),[r[i] for i in indices])) for r in table.get('data',[])]
        if not rows: continue
        bars=parse(rows)
        if any(not b[0].startswith(f'{year}-{month:02d}-') for b in bars): raise ValueError('history month mismatch')
        return bars
    raise ValueError('no recognized OHLC table; fields='+str([t.get('fields') for t in obj.get('tables',[]) or [obj]]))
def backfill(bars, anchor, loader=history_month, target=120):
    for offset in range(12):
        if len(bars)>=target: break
        n=anchor.year*12+anchor.month-1-offset; y,m=divmod(n,12); m+=1
        try:
            fresh=loader(y,m); bars=merge(fresh,bars); print(f'History {y}-{m:02d}: {len(fresh)} bars; total {len(bars)}',flush=True)
        except Exception as e: print(f'History {y}-{m:02d}: {type(e).__name__}: {e}',flush=True)
    return bars
# R381. Extend from the oldest verified month in small batches.
def extend_months(bars, calendar, loader=history_month, limit=1200, batch=2):
    if not bars or len(bars)>=limit:return bars
    if calendar.get('schema')!='chaopan-taiex-daily-v1' or calendar.get('missingMonths')!=[]:return bars
    dates=[b[0] for b in calendar['bars']]
    if not dates or dates!=sorted(set(dates)) or dates[-1]!=calendar['asOf'] or bars[0][0] not in dates:return bars
    for _ in range(batch):
        if len(bars)>=limit:break
        i=dates.index(bars[0][0])
        if not i:break
        anchor=dt.date.fromisoformat(dates[i-1])
        month=dates[i-1][:7]
        expected=[d for d in dates[:i] if d[:7]==month]
        try:
            fresh=loader(anchor.year,anchor.month)
            if any(b[0][:7]!=month for b in fresh):raise ValueError('wrong month')
            prior={b[0]:b for b in bars}
            if any(b[0] in prior and b[1:5]!=prior[b[0]][1:5] for b in fresh):raise ValueError('conflicting overlap')
            prefix=[b for b in fresh if b[0]<bars[0][0]]
            if not prefix or [b[0] for b in prefix]!=expected:raise ValueError('incomplete month')
            merged=merge(prefix,bars)
            if any((dt.date.fromisoformat(b[0])-dt.date.fromisoformat(a[0])).days>20 or abs(b[4]/a[4]-1)>.35 for a,b in zip(merged[:len(prefix)],merged[1:])):raise ValueError('discontinuity')
            bars=merged[-limit:]
        except Exception as e:
            print('R381 OTC history pending',month,type(e).__name__,flush=True);break
    return bars


def main():
    p=pathlib.Path('data/otc-daily.json'); fresh=parse(fetch('tpex_index')); old=json.loads(p.read_text()) if p.exists() else {'bars':[]}; bars=merge(old['bars'],fresh)
    print(f'OpenAPI: {len(fresh)} bars, {fresh[0][0]} to {fresh[-1][0]}',flush=True)
    bars=backfill(bars,dt.date.fromisoformat(fresh[-1][0])); print(f'Final: {len(bars)} bars, {bars[0][0]} to {bars[-1][0]}',flush=True)
    if len(bars)<120: raise ValueError(f'Only {len(bars)} valid bars; initial target 120; existing file preserved')
    if os.environ.get('GITHUB_ACTIONS')=='true':
        try:
            cal=json.loads(pathlib.Path('data/taiex-daily.json').read_bytes())
            bars=extend_months(bars,cal)
        except Exception as ex:print('R381 OTC history deferred',type(ex).__name__)
    obj={'schema':'chaopan-otc-daily-v1','source':'TPEx/tpex_index','asOf':bars[-1][0],'bars':bars}; p.parent.mkdir(exist_ok=True); tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,ensure_ascii=False)); os.replace(tmp,p)
if __name__=='__main__': main()

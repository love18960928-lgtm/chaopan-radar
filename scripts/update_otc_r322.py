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



# Official TPEx 日成交量值、指數. Only the standard stock report qualifies here.
# Use Gregorian month requests and validate every returned ROC or Gregorian day.
VOLUME_SOURCE='TPEx/afterTrading/tradingIndex'
VOLUME_LABEL='上櫃股票（等價、零股與盤後定價），成交張數換算股數'

def parse_volume_month(obj,month):
    import re
    if not isinstance(obj,dict) or str(obj.get('stat','ok')).lower()!='ok':
        raise ValueError('invalid TPEx volume report')
    candidates=[]
    for t in obj.get('tables') or [obj]:
        if not isinstance(t,dict):continue
        h=[''.join(str(x).split()).replace('（','(').replace('）',')') for x in t.get('fields',[])]
        h=['日期' if x=='資料日期' else x for x in h]
        # Units must be part of the official label. Amount and trade count are unusable.
        scale={'成交張數':1000,'成交量(張)':1000,'成交股數':1,'成交量(股)':1}
        cols=[i for i,v in enumerate(h) if v in scale]
        if len(cols)!=1 or h.count('日期')!=1 or h.count('櫃買指數')!=1:continue
        idx=cols[0]
        data={}
        for row in t.get('data') or []:
            if not isinstance(row,list) or len(row)!=len(h):raise ValueError('incorrect column count')
            raw=str(row[h.index('日期')]).strip()
            if not re.fullmatch(r'(?:\d{3,4}/\d{2}/\d{2}|\d{3,4}-\d{2}-\d{2}|\d{7,8})',raw):
                raise ValueError('invalid report date')
            d=date(raw)
            if d[:7]!=month or d in data:raise ValueError('wrong month or duplicate')
            value=str(row[idx]).strip()
            point=str(row[h.index('櫃買指數')]).strip()
            if not re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)',value) or not re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?',point):
                raise ValueError('invalid unit, price or missing value')
            v=int(value.replace(',',''))*scale[h[idx]]
            c=num(point)
            if not 0<v<=9007199254740991 or c<=0:raise ValueError('invalid volume or close')
            data[d]=(c,v)
        if data:candidates.append(data)
    if len(candidates)!=1:raise ValueError('unrecognized or ambiguous TPEx volume columns')
    return candidates[0]

def volume_month(month):
    from urllib.parse import urlencode
    import time
    time.sleep(.65)
    url='https://www.tpex.org.tw/www/zh-tw/afterTrading/tradingIndex?'+urlencode(
        {'date':month.replace('-','/')+'/01','response':'json'})
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0',
        'Referer':'https://www.tpex.org.tw/zh-tw/mainboard/trading/info/daily-indices.html',
        'Accept':'application/json'})
    with urllib.request.urlopen(req,timeout=12) as res:
        from urllib.parse import urlparse
        if res.status!=200 or urlparse(res.geturl()).hostname!='www.tpex.org.tw':
            raise ValueError('unexpected TPEx response')
        raw=res.read(1000001)
    if len(raw)>1000000:raise ValueError('unexpected response size')
    return json.loads(raw.decode('utf-8-sig'))

def add_volumes(bars,loader=volume_month,budget=5):
    """Validate corrections by day and close. Never replace a missing observation with zero."""
    work=[list(b) for b in bars]
    if not bars or budget<1:return work
    wanted={b[0][:7] for b in work if b[5] is None}
    wanted.add(work[-1][0][:7])
    for month in sorted(wanted,reverse=True)[:budget]:
        try:
            rows=parse_volume_month(loader(month),month)
            hits=0
            for b in work:
                match=rows.get(b[0])
                if match is not None and match[0]==b[4]:
                    b[5]=match[1]
                    hits+=1
            print('TPEx volume matches',month,hits,flush=True)
        except Exception as exc:
            print('TPEx volume pending',month,type(exc).__name__,flush=True)
    return work

def seed_verified_volumes(bars,src):
    """Optional verified historical observations. Missing file must not block daily updates."""
    import csv
    work=[list(b) for b in bars]
    if not src.is_file():return work
    try:
        mapping={}
        with src.open(encoding='utf-8-sig',newline='') as f:
            reader=csv.reader(f)
            if next(reader)!=['date','tpex_close','traded_lots']:raise ValueError('seed unit')
            for d,c,v in reader:
                if date(d)!=d or d in mapping or not v.isdigit() or not 0<int(v)<9007199254741 or num(c)<=0:
                    raise ValueError('invalid historical observation')
                mapping[d]=(num(c),int(v)*1000)
    except (ValueError,StopIteration,TypeError,csv.Error,OSError,OverflowError):
        return work
    for b in work:
        match=mapping.get(b[0])
        if b[5] is None and match and b[4]==match[0]:b[5]=match[1]
    return work

def update_volumes(bars,old,seed,loader=volume_month):
    prior={b[0]:b[4] for b in old}
    work=[list(b) for b in bars]
    for b in work:
        if b[0] in prior and prior[b[0]]!=b[4]:b[5]=None
    return add_volumes(seed_verified_volumes(work,seed),loader)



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
    bars=update_volumes(bars,old['bars'],pathlib.Path(__file__).with_name('r382_otc_lots.csv'))
    obj={'schema':'chaopan-otc-daily-v1','source':'TPEx/tpex_index','asOf':bars[-1][0],'bars':bars}
    available=sum(b[5] is not None for b in bars)
    if available:
        obj.update(volumeUnit='shares',volumeSource=VOLUME_SOURCE,volumeNote=VOLUME_LABEL,
                   volumeCoverage={'verified':available,'missing':len(bars)-available})
    print('TPEx share volume',available,'/',len(bars),flush=True)
    p.parent.mkdir(exist_ok=True); tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,ensure_ascii=False)); os.replace(tmp,p)
if __name__=='__main__': main()

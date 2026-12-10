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
def main():
    p=pathlib.Path('data/otc-daily.json'); bars=parse(fetch('tpex_index')); old=json.loads(p.read_text()) if p.exists() else {'bars':[]}; bars=merge(old['bars'],bars); obj={'schema':'chaopan-otc-daily-v1','source':'TPEx/tpex_index','asOf':bars[-1][0],'bars':bars}; p.parent.mkdir(exist_ok=True); tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,ensure_ascii=False)); os.replace(tmp,p)
if __name__=='__main__': main()

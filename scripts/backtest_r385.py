"""Offline reproducible sample replay. No publication/fill or adjusted-return claim."""
import json,sys
from pathlib import Path
from datetime import timedelta
from statistics import mean
from structure_v25 import cycle_judgement
from performance import calendar_diary

def run(root):
    history=json.loads((root/'storage/history.json').read_bytes())
    cal=json.loads((root/'data/taiex-daily.json').read_bytes())
    stocks={s['market']+s['code']:s for s in history['stocks']}
    dates=[b[0] for b in cal['bars']]
    end=min(dates[-1],max(s['bars'][-1][0] for s in stocks.values() if s.get('bars')))
    dates=[d for d in dates if d<=end]
    days=dates[-45:]
    eligible=sorted(k for k,s in stocks.items() if sum(b[0]<days[0] for b in s.get('bars',[]))>=120)
    picks=list(dict.fromkeys([k for k in ('上市2454','上市2330') if k in eligible]+[eligible[i*len(eligible)//6] for i in range(6)]))
    version='r385-calendar-research'
    events=[];checks=0;signals=0;violations=[];missing=0
    caches={k:{} for k in picks}
    for day in days:
        rows=[]
        for k in picks:
            st=stocks[k]
            b=[b for b in st['bars'] if b[0]<=day]
            if len(b)<61 or b[-1][0]!=day:missing+=1;continue
            r=cycle_judgement(b,_prefix_cache=caches[k])
            checks+=1
            cycle=r.get('cycle')
            if cycle and not cycle.get('levelKnownBy','')<cycle['eventDate']:
                violations.append([k,day,cycle])
            if r.get('priceBreakout'):
                signals+=1
                rows.append(dict(code=st['code'],market=st['market'],name=st['name'],date=day,close=b[-1][4],priceConfirmed=True,neck=r.get('primaryNeckline')))
        _,events=calendar_diary(events,stocks,rows,day,day+'T15:00:00+08:00',cal,version)
        print(day,checks,signals,file=sys.stderr,flush=True)
    sample,_=calendar_diary(events,stocks,[],end,end+'T15:00:00+08:00',cal,version)
    # Separate historic R383 signal replay, relabelled solely in memory. Not R385 signals.
    old=[dict(e,signalRulesVersion=version) for e in history.get('signalEvents',[]) if e.get('signalRulesVersion')=='r383-calendar-research']
    # R381 base may predate R383 publication; otherwise replay archived legacy observations.
    if not old:old=[dict(e,signalRulesVersion=version) for e in history.get('signalEvents',[])]
    groups={}
    for e in old:groups[(e['date'],e['market'],e['code'])]=e
    old=list(groups.values())
    archived,_=calendar_diary(old,stocks,[],end,end+'T00:00:00+08:00',cal,version)
    print(json.dumps(dict(end=end,picks=picks,start=days[0],checks=checks,missing=missing,signals=signals,selection='two named stocks plus six deterministic code positions with >=120 bars before start; stored universe may omit delisted symbols',
      timingViolations=violations,sample=sample,archivedSignalReplay=archived),ensure_ascii=False,indent=2))

if __name__=='__main__':run(Path(sys.argv[1] if len(sys.argv)>1 else '.'))

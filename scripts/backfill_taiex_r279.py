"""Resume official monthly TAIEX history without dropping existing bars."""
import datetime as dt
import json
import time
from pathlib import Path
import update_taiex_daily as src

def extend(old, today, fetcher=src.monthly, batch=12, delay=1):
    rows=src.verified_rows(old,today)
    done=set(old.get('r279VerifiedMonths',[]))
    months=[m for m in src.months_back(today,(today.year-1999)*12+today.month) if m.strftime('%Y-%m') not in done and m<dt.date.fromisoformat(old['asOf']).replace(day=1)]
    failures=[]
    attempts=dict(old.get("r280Attempts",{}))
    # Extend the newest contiguous history first; isolated old islands cannot
    # safely contribute to chart indicators until the intervening gap is filled.
    months.sort(key=lambda m:(attempts.get(m.strftime("%Y-%m"),0),-m.toordinal()))
    for m in months[:batch]:
        key=m.strftime('%Y-%m')
        attempts[key]=attempts.get(key,0)+1
        before=len(rows)
        try:
            part=src.parse_month_ohlc(fetcher(m,src.INDEX_PATHS[0]),m)
            if any(d not in part for d in rows if d.startswith(key)): raise ValueError('missing existing date')
            try: vol=src.parse_volume(fetcher(m,'exchangeReport/FMTQIK'),{d:b[3] for d,b in part.items()})
            except Exception: vol={}
            incoming={d:[d,*b,vol.get(d)] for d,b in part.items()}
            rows.update(src.preserve_verified_overlap(rows,incoming)); done.add(key); print(key, "OK", "added",len(rows)-before, "total",len(rows),flush=True)
        except Exception as exc: failures.append(key); print(key,str(exc)[:160],flush=True)
        if delay: time.sleep(delay)
    out=dict(old,bars=[rows[d] for d in sorted(rows)],r279VerifiedMonths=sorted(done),r279PendingMonths=[m.strftime('%Y-%m') for m in months if m.strftime('%Y-%m') not in done],r279FailedMonths=failures,r280Attempts=attempts)
    # Preserve existing recent-session calendar metadata; do not certify old gaps.
    src.verified_rows(out,today)
    return out

if __name__=='__main__':
    p=Path('data/taiex-daily.json'); old=json.loads(p.read_text()); today=dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    out=extend(old,today); tmp=p.with_suffix('.tmp'); tmp.write_text(json.dumps(out,ensure_ascii=False,separators=(',',':'))+'\n'); tmp.replace(p)
    print('R280',len(out['bars']), 'added',len(out['bars'])-len(old['bars']), 'pending months',len(out['r279PendingMonths']), 'failed',len(out['r279FailedMonths']),flush=True)
    if out['r279FailedMonths']: print('::warning::Historical months failed; retained for retry',flush=True)

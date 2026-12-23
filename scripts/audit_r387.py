"""Offline R387 release integrity audit. Never claims securities-master completeness.

Usage: python scripts/audit_r387.py --root . --output /tmp/r387-audit.json
Works from bundled files; no network, lookahead or broker execution assumptions.
"""
from __future__ import annotations
import argparse
import collections
import datetime as dt
import json
from pathlib import Path


def load(p):
    return json.loads(p.read_bytes())


def run(root):
    root = Path(root)
    snap = load(root/'data/radar.json')
    universe = load(root/'data/universe.json')
    history = load(root/'storage/history.json')
    calendar = load(root/'data/taiex-daily.json')
    etf = load(root/'data/etf-daily.json')
    day = snap.get('asOf')
    actual = collections.Counter(r.get('market') for r in universe.get('rows', []))
    declared = universe.get('marketCount') or {}
    cdates = [b[0] for b in calendar.get('bars', [])]
    trailing = [x for x in cdates if x <= day][-60:]
    stock_gaps = []
    bydate = {}
    for s in history.get('stocks', []):
        if s.get('market') not in ('上市','上櫃') or not s.get('bars'):
            continue
        bars = s['bars']
        dates = {b[0] for b in bars if b[0] <= day}
        if not dates or not trailing or max(dates) < trailing[0]:
            continue
        observed = sum(d in dates for d in trailing if d >= min(dates))
        expected = sum(d >= min(dates) for d in trailing)
        if expected != observed:
            stock_gaps.append({'market': s.get('market'), 'code': s.get('code'),
                               'missing':expected-observed, 'reason':'unclassified'})
        bydate[s.get('market','')+s.get('code','')] = dates
    quality = dict(
        asOf=day,
        snapshotAsOf=snap.get('asOf'),
        universeAsOf=universe.get('asOf'),
        calendarAsOf=calendar.get('asOf'),
        rowCount=len(universe.get('rows',[])),
        actualMarketCount=dict(actual), declaredMarketCount=declared,
        marketCountMatches=(dict(actual)==declared),
        corporateActionCoverage= dict(collections.Counter(r.get('corporateActionCoverage','not-present') for r in universe.get('rows',[]))),
        securitiesMasterStatus='NOT_AVAILABLE',
        suspendedAndDelistedRegistry='NOT_AVAILABLE',
        recent60TradingSessions=len(trailing),
        stocksWithUnclassifiedMissingCalendarSessions=len(stock_gaps),
        worstUnclassifiedMissingSessions=max((x['missing'] for x in stock_gaps), default=0),
        examples=sorted(stock_gaps,key=lambda x:-x['missing'])[:10],
        frozenCohortDailySeals=len((history.get('signalDaySeals') or {}).get('r387-calendar-research',{})),
        publicationProofStatus='NOT_AVAILABLE',
        etf=dict(asOf=etf.get('asOf'),watchlistCount=len(etf.get('rows',[])),
                 warnings=len(etf.get('warnings') or []),
                 pastPending=[r['code'] for r in etf.get('rows',[]) if (r.get('distributionDetail') or {}).get('nextExPending') and (r.get('distributionDetail') or {}).get('nextExPending')<=etf.get('asOf','')]),
        bytes={name:(root/'data'/name).stat().st_size for name in ('radar.json','universe.json','etf-daily.json')},
        verification='OFFLINE snapshot inspection only, not a production publish or trading P&L audit')
    quality['gatePassed']=quality['marketCountMatches'] and quality['asOf']==quality['calendarAsOf'] and not stock_gaps and quality['securitiesMasterStatus']=='VERIFIED'
    return quality


def main(argv=None):
    ap=argparse.ArgumentParser(); ap.add_argument('--root',default='.'); ap.add_argument('--output')
    args=ap.parse_args(argv)
    report=run(args.root)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if args.output:
        p=Path(args.output)
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return 0

if __name__=='__main__':
    raise SystemExit(main())

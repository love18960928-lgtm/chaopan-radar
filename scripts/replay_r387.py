"""Offline per-day-prefix event discovery; does NOT produce investment returns.

Unlike a retrospective scan through today's neckline, every session is an
independent analysis of exactly the OHLCV available through THAT session.
Historical events are appended (including later failures), not reconstructed
from the final active pressure zone. Missing days are counted, never skipped
as though they were consecutive sessions. This is NOT an all-universe OOS test.
"""
import argparse
import hashlib
import json
from pathlib import Path
from structure_v25 import cycle_judgement


def replay(history, calendar, *, end=None, trading_days=45, max_stocks=48):
    dates = [b[0] for b in calendar['bars']]
    if (calendar.get('schema') != 'chaopan-taiex-daily-v1' or
        calendar.get('missingMonths') != [] or
        not dates or dates != sorted(set(dates)) or
        calendar.get('asOf') != dates[-1]):
        raise ValueError('Trading day calendar must be complete and sorted')
    end = end or min(calendar.get('asOf',dates[-1]), dates[-1])
    dates = [d for d in dates if d <= end]
    days = dates[-trading_days:]
    if not days or max_stocks < 1 or calendar.get('missingMonths') != []:
        raise ValueError('Invalid official calendar or parameters')
    eligible = sorted((s for s in history.get('stocks',[])
                       if s.get('market') in ('上市','上櫃') and
                       sum(b[0] < days[0] for b in s.get('bars',[])) >= 120),
                      key=lambda s: (s['market'],s['code']))
    # Distributed deterministic sample; no after-the-fact winner selection.
    if len(eligible) > max_stocks:
        eligible = [eligible[i * len(eligible)//max_stocks] for i in range(max_stocks)]
    events=[]; problems=[]; scans=0; gaps=0; excluded_gap_days=0; excluded_warmup_days=0
    day_positions={d:i for i,d in enumerate(dates)}
    for s in eligible:
        rows=[b for b in s['bars'] if b[0]<=days[-1]]
        if len({b[0] for b in rows})!=len(rows):
            problems.append((s['code'],'duplicate dates'))
            continue
        if [b[0] for b in rows]!=sorted(b[0] for b in rows):
            problems.append((s['code'],'unordered dates'))
            continue
        prefix=[];j=0;cache={}
        for day in days:
            while j<len(rows) and rows[j][0]<=day:
                prefix.append(rows[j]);j+=1
            if not prefix or prefix[-1][0]!=day:
                gaps+=1
                continue
            # A valid OHLCV record today does not prove the preceding sessions
            # were continuous. Never interpret a suspension/missing quote as
            # an ordinary adjacent candle in historical event statistics.
            pos=day_positions[day]
            if pos < 119:
                excluded_warmup_days+=1
                continue
            window=dates[pos-119:pos+1]
            observed={b[0] for b in prefix if window[0]<=b[0]<=day}
            if len(observed)!=120 or any(d not in observed for d in window):
                excluded_gap_days+=1
                continue
            value=cycle_judgement(prefix,_prefix_cache=cache)
            scans+=1
            if not value.get('priceBreakout'):
                continue
            cycle=value.get('cycle') or {}
            # A confirmed event must be dated today and known level must predate it.
            eventdate=cycle.get('eventDate')
            knownby=cycle.get('levelKnownBy')
            if eventdate!=day or not knownby or knownby>=day:
                problems.append((s['code'],day,eventdate,knownby))
                continue
            events.append(dict(date=day,market=s['market'],code=s['code'],
                               levelKnownBy=knownby, eventDate=eventdate,
                               source='daily prefix only'))
    return dict(end=days[-1], start=days[0], maxStocks=max_stocks,
                sampledStocks=len(eligible), scans=scans, missingSessions=gaps,
                excludedDueToUnclassified120SessionGaps=excluded_gap_days,
                excludedDueToInsufficientCalendarWarmup=excluded_warmup_days,
                confirmedEvents=len(events), events=events,
                timingViolations=problems,
                source='immutable local OHLCV archive, raw and potentially unadjusted',
                publishEvidence=False, companyActionsVerified=False,
                executionVerified=False, walkForwardResearch=True,
                oosValidated=False, winRate=None,
                survivorUniverseRisk=True, missingListingSuspensionRegistry=True,
                warning='歷史 prefix 逐日重新發現；不是完整生產管線、全市場/樣本外或真實交易績效')


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',default='.')
    ap.add_argument('--days',type=int,default=45)
    ap.add_argument('--stocks',type=int,default=48)
    ap.add_argument('--output')
    args=ap.parse_args()
    root=Path(args.root)
    report=replay(json.loads((root/'storage/history.json').read_bytes()),
                  json.loads((root/'data/taiex-daily.json').read_bytes()),
                  trading_days=args.days,max_stocks=args.stocks)
    if args.output:
        Path(args.output).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='events'},ensure_ascii=False,indent=2))
    if report['timingViolations']:
        raise SystemExit(2)


if __name__=='__main__':
    main()

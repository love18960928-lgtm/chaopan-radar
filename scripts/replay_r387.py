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
from research_cohort_r387 import _valid_bar


def replay(history, calendar, *, end=None, trading_days=45, max_stocks=48,
           shard_index=0, shard_count=1, source_fingerprint=None,
           model_fingerprint=None):
    dates = [b[0] for b in calendar['bars']]
    if (calendar.get('schema') != 'chaopan-taiex-daily-v1' or
        calendar.get('missingMonths') != [] or
        not dates or dates != sorted(set(dates)) or
        calendar.get('asOf') != dates[-1]):
        raise ValueError('Trading day calendar must be complete and sorted')
    end = end or min(calendar.get('asOf',dates[-1]), dates[-1])
    dates = [d for d in dates if d <= end]
    days = dates[-trading_days:]
    if (not days or max_stocks < 0 or shard_count < 1 or
            not 0 <= shard_index < shard_count or calendar.get('missingMonths') != []):
        raise ValueError('Invalid official calendar, stock limit, or shard parameters')
    eligible = sorted((s for s in history.get('stocks',[])
                       if s.get('market') in ('上市','上櫃') and
                       sum(b[0] < days[0] for b in s.get('bars',[])) >= 120),
                      key=lambda s: (s['market'],s['code']))
    # Source-level uniqueness matters before picking which shard processes a
    # security. Otherwise the same code can be counted twice as independent.
    keys = [(s['market'], s['code']) for s in eligible]
    if len(keys) != len(set(keys)):
        raise ValueError('Duplicate securities in historical research archive')
    # A stock limit of zero requests the whole archive. Shards partition the
    # same *global* code-sorted universe, not a profit-selected local subset.
    if max_stocks and len(eligible) > max_stocks:
        eligible = [eligible[i * len(eligible)//max_stocks] for i in range(max_stocks)]
    globally_selected = len(eligible)
    eligible = [s for idx, s in enumerate(eligible) if idx % shard_count == shard_index]
    events=[]; problems=[]; scans=0; gaps=0; excluded_gap_days=0; excluded_warmup_days=0
    excluded_invalid_days=0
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
            # A zero-volume placeholder or invalid OHLC is not a trading bar.
            window_bars = [b for b in prefix if window[0] <= b[0] <= day]
            if any(not _valid_bar(b) for b in window_bars):
                excluded_invalid_days += 1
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
                shardIndex=shard_index, shardCount=shard_count,
                globalSampledStocks=globally_selected, sampledStocks=len(eligible),
                fullHistoricalArchiveRequested=max_stocks == 0,
                sourceFingerprint=source_fingerprint, modelFingerprint=model_fingerprint,
                scans=scans, missingSessions=gaps,
                excludedDueToUnclassified120SessionGaps=excluded_gap_days,
                excludedDueToInvalidOrZeroVolumeSessions=excluded_invalid_days,
                excludedDueToInsufficientCalendarWarmup=excluded_warmup_days,
                confirmedEvents=len(events), events=events,
                timingViolations=problems,
                source='mutable local OHLCV snapshot, raw and potentially unadjusted',
                publishEvidence=False, companyActionsVerified=False,
                executionVerified=False, walkForwardResearch=True,
                oosValidated=False, winRate=None,
                survivorUniverseRisk=True, missingListingSuspensionRegistry=True,
                warning='歷史 prefix 逐日重新發現；不是完整生產管線、全市場/樣本外或真實交易績效')


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',default='.')
    ap.add_argument('--days',type=int,default=45)
    ap.add_argument('--stocks',type=int,default=48,help='0=all historical stocks; default=48')
    ap.add_argument('--shard-index',type=int,default=0,help='zero-based deterministic stock shard')
    ap.add_argument('--shard-count',type=int,default=1,help='number of shards to split replay into')
    ap.add_argument('--end',help='ISO end date, at or before last archived index session')
    ap.add_argument('--output')
    args=ap.parse_args()
    root=Path(args.root)
    # Hash byte-for-byte input archives and the causal structure code so that
    # separately run shards can reject stale / mixed-source combinations.
    history_bytes = (root/'storage/history.json').read_bytes()
    calendar_bytes = (root/'data/taiex-daily.json').read_bytes()
    source_hasher = hashlib.sha256()
    source_hasher.update(history_bytes)
    source_hasher.update(b'\x00')
    source_hasher.update(calendar_bytes)
    src_digest = source_hasher.hexdigest()
    rules_digest = hashlib.sha256()
    for rel in ('scripts/replay_r387.py','scripts/structure_v25.py',
                'scripts/structure_v24.py','scripts/structure_v23.py',
                'scripts/research_cohort_r387.py'):
        rules_digest.update(rel.encode()); rules_digest.update((root/rel).read_bytes())
    report=replay(json.loads(history_bytes), json.loads(calendar_bytes),
                  end=args.end, trading_days=args.days,max_stocks=args.stocks,
                  shard_index=args.shard_index, shard_count=args.shard_count,
                  source_fingerprint=src_digest,model_fingerprint=rules_digest.hexdigest())
    if args.output:
        Path(args.output).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='events'},ensure_ascii=False,indent=2))
    if report['timingViolations']:
        raise SystemExit(2)


if __name__=='__main__':
    main()

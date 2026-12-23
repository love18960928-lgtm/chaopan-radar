"""R387 fail-closed, **research-only** EOD cohort.

Signals are NOT public delivery evidence. Daily seals are persisted separately from
signals, including zero-signal days. Returns are frozen when the day first matures.
Incomplete corporate actions / security lifecycle / fill evidence are explicitly
unresolved, never silently omitted from the signal denominator.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
from pathlib import Path
from collections import Counter

from performance import MODEL_ROUNDTRIP_COST_PCT

VERSION = 'r387-calendar-research'
HORIZONS = (5, 10, 20)


def rules_fingerprint(root):
    """Deterministic code identity, not a hard-coded manually edited label."""
    rels = ('scripts/collector.py','scripts/rules.py','scripts/structure_v25.py',
            'scripts/risk_v22.py','scripts/research_cohort_r387.py')
    digest = hashlib.sha256()
    for rel in rels:
        digest.update(rel.encode('utf-8'))
        digest.update((Path(root) / rel).read_bytes())
    return VERSION + '-' + digest.hexdigest()[:12]


def _sha256(item):
    return hashlib.sha256(json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str).encode()).hexdigest()


def _calendar(calendar, day):
    if not isinstance(calendar, dict) or calendar.get('schema') != 'chaopan-taiex-daily-v1' or calendar.get('missingMonths') != []:
        return None
    bars = calendar.get('bars') or []
    try:
        dates = [b[0] for b in bars]
        if not dates or dates != sorted(set(dates)) or dates[-1] != day or calendar.get('asOf') != day:
            return None
        for d in dates:
            if dt.date.fromisoformat(d).isoformat() != d:
                return None
    except (ValueError, IndexError, TypeError, AttributeError):
        return None
    return dates


def _timely(generated, day):
    try:
        instant = dt.datetime.fromisoformat(generated)
        if instant.tzinfo is None or instant.utcoffset() is None:
            return False
        local = instant.astimezone(dt.timezone(dt.timedelta(hours=8)))
        return local.date().isoformat() == day and local.hour >= 14
    except (TypeError, ValueError, OverflowError):
        return False


def _action_state(row):
    """`unverified` is not a verified no-event statement."""
    if row.get('rawSignalBlockedByAction') or row.get('corporateActionStatus') in ('unresolved', 'conflict'):
        return 'unresolved'
    if row.get('corporateActionCoverage') == 'verifiedFullHistory' and row.get('priceBasis') == 'adjusted-ohlc':
        return 'verified'
    return 'unverified'


def run_cohort(existing, day_seals, stocks, candidates, day, generated, calendar,
               version=VERSION, *, quote_coverage_ok=True):
    """Return (summary, *new* event list, *new* day seals). No input is mutated.

    `quote_coverage_ok` requires independent securities-master reconciliation.
    Without it, day scans still seal as provisional research, but ALL outcome
    metrics remain unresolved. Never advertise these as verified P&L.
    """
    events = [dict(e) for e in existing]
    seals = json.loads(json.dumps(day_seals or {}))
    days = _calendar(calendar, day)
    source_ok = bool(days and _timely(generated, day))
    partition = seals.setdefault(version, {})
    existing_seal = partition.get(day)
    qualifying = sorted((r for r in candidates
                         if r.get('date') == day and r.get('priceConfirmed') and r.get('market') and r.get('code')),
                        key=lambda r: (r['market'], r['code']))
    keys = [(r['market'], r['code']) for r in qualifying]
    if len(keys) != len(set(keys)):
        source_ok = False
    is_new_seal = False
    rejected_rerun = 0
    if source_ok and existing_seal is None:
        # Seal even an empty day. An unchanged date with later newly discovered
        # candidates must not silently backfill in the performance cohort.
        digest = _sha256([(r['market'], r['code'], r.get('close'),
                           (r.get('breakoutSequence') or {}).get('level')) for r in qualifying])
        partition[day] = dict(date=day, rulesVersion=version, signalCount=len(qualifying),
                              scannedAt=generated, candidateDigest=digest,
                              verifiedPublishedAt=None, publicCommit=None,
                              quoteCoverage='independent-master-verified' if quote_coverage_ok else 'unverified-provisional',
                              researchOnly=True, publicationProofVerified=False)
        is_new_seal = True
        seen = {(e.get('date'), e.get('market'), e.get('code'), e.get('signalRulesVersion')) for e in events}
        for r in qualifying:
            key = (day, r['market'], r['code'], version)
            if key in seen:
                continue
            events.append(dict(date=day, market=r['market'], code=r['code'], name=r.get('name'),
                               signalRulesVersion=version, signalClose=r.get('close'),
                               neck=(r.get('breakoutSequence') or {}).get('level') or r.get('neck'),
                               generatedAt=generated, publishedAt=None, publicCommit=None,
                               priceBasis=r.get('priceBasis', 'raw'), onePriceLimit=r.get('onePriceLimit',False),
                               corporateActionCoverage=r.get('corporateActionCoverage', 'unverified'),
                               actionAudit=_action_state(r), quoteCoverageVerified=bool(quote_coverage_ok),
                               frozenOutcomes={}, researchOnly=True))
            seen.add(key)
    elif existing_seal is not None:
        previous = {(e.get('market'), e.get('code')) for e in events
                    if e.get('date') == day and e.get('signalRulesVersion') == version}
        rejected_rerun = len(set(keys) - previous)

    cohort = [e for e in events if e.get('signalRulesVersion') == version]
    index = {d: i for i, d in enumerate(days)} if days else {}
    for e in cohort:
        frozen = dict(e.get('frozenOutcomes') or {})
        # Do not mutate or backfill any outcome when current market calendar is invalid.
        if not days or e['date'] not in index:
            continue
        i = index[e['date']]
        stock = stocks.get(e['market'] + e['code'], {})
        bars = {b[0]: b for b in stock.get('bars', []) if len(b) >= 6 and b[0] <= day}
        for h in HORIZONS:
            label = str(h)
            if label in frozen:
                continue
            if len(days) - i - 1 < h:
                e['status' + label] = 'pending'
                continue
            window = days[i+1:i+1+h]
            status = 'evaluated'
            gross = net = None
            if not e.get('quoteCoverageVerified'):
                status = 'securityMasterUnverified'
            elif e.get('actionAudit') != 'verified':
                status = 'corporateActionUnverified'
            elif e['date'] not in bars:
                status = 'signalBarMissing'
            elif any(d not in bars for d in window):
                status = 'missingSessionUnclassified'
            elif any(not isinstance(bars[d][5], (int, float)) or bars[d][5] <= 0 for d in window):
                status = 'zeroVolumeOrSuspendedUnclassified'
            elif any(not all(isinstance(x, (int, float)) and math.isfinite(x) and x > 0 for x in bars[d][1:5]) for d in window):
                status = 'invalidOHLC'
            else:
                first, last = bars[window[0]], bars[window[-1]]
                # 1-lot scenario with max 5% of opening day's traded lots.
                # Even when this passes, no proof of queue priority or actual fill.
                if first[2] == first[3] or e.get('onePriceLimit'):
                    status = 'lockedEntryUnresolved'
                elif first[5] < 20:
                    status = 'lowParticipationUnresolved'
                elif last[2] == last[3]:
                    status = 'lockedExitUnresolved'
                else:
                    gross = round(100 * (float(last[4]) / float(first[1]) - 1), 2)
                    net = round(gross - MODEL_ROUNDTRIP_COST_PCT, 2)
            e['status' + label] = status
            e['return' + label + 'Pct'] = gross
            e['netReturn' + label + 'Pct'] = net
            payload = dict(status=status, grossReturnPct=gross, netReturnPct=net,
                           observedAt=day, sessionCount=h,
                           inputDigest=_sha256([bars.get(d) for d in [e['date'], *window]]),
                           executionModel='one-lot-at-next-open-5pct-volume-cap-research')
            frozen[label] = payload
        e['frozenOutcomes'] = frozen
    summary = dict(version=version, asOf=day, researchOnly=True, calendarReady=bool(days),
                   quoteCoverageReady=bool(quote_coverage_ok),
                   acceptedNewDaySeal=is_new_seal, daySealed=day in partition,
                   sealedZeroSignalDays=sum(x.get('signalCount') == 0 for x in partition.values()),
                   rejectedSameDayLateSignals=rejected_rerun,
                   cohortRecorded=len(cohort), previousRulesSignals=len(events) - len(cohort),
                   publicationVerified=False, adjustedCorporateActionCoverageVerified=False,
                   portfolioPerformanceVerified=False,
                   warning='研究紀錄：歷史權息、證券主檔/停牌、公開發布時間與委託成交未證實；不得聲稱勝率或組合績效。')
    for h in HORIZONS:
        outcomes = Counter(e.get('status' + str(h), 'pending') for e in cohort)
        vals = [e.get('netReturn' + str(h) + 'Pct') for e in cohort
                if e.get('status' + str(h)) == 'evaluated' and e.get('netReturn' + str(h) + 'Pct') is not None]
        summary['outcomes' + str(h)] = dict(outcomes)
        summary['sample' + str(h)] = len(vals)
        summary['conditionalNetAverage' + str(h)] = round(sum(vals) / len(vals), 2) if len(vals) >= 30 else None
        # A conditional sample is not the all-signals win rate.
        summary['netWinRate' + str(h)] = None
        summary['netAvgReturn' + str(h)] = None
    return summary, events, seals

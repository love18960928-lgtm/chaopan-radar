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


def _valid_bar(bar):
    """Reject fabricated/invalid OHLC and ambiguous units before measuring P&L."""
    if not isinstance(bar, (list, tuple)) or len(bar) < 6:
        return False
    values = bar[1:6]
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool)
               and math.isfinite(x) and x > 0 for x in values):
        return False
    o, high, low, close, volume_lots = values
    return low <= min(o, close) <= max(o, close) <= high


def _event_digest(events):
    """Content fingerprint excludes later outcome status but includes immutable entry facts."""
    keys = [(e.get('market'), e.get('code'), e.get('signalClose'),
             e.get('neck'), e.get('generatedAt'), e.get('priceBasis'),
             e.get('actionAudit'), e.get('corporateActionCoverage'),
             e.get('quoteCoverageVerified'), e.get('onePriceLimit'),
             e.get('barVolumeUnit'), e.get('barVolumeVerifiedFrom')) for e in events]
    return _sha256(sorted(keys, key=lambda x: (str(x[0]), str(x[1]))))


def _outcome_digest(events, horizon):
    """A day/horizon seal protects mature outcome *values*, not only input signals.

    This detects accidental edits inside our local saved archive. The seal lives
    beside the values and is NOT a public, cryptographically immutable receipt.
    """
    label = str(horizon)
    items = [(e.get('market'), e.get('code'),
              e.get('status' + label), e.get('return' + label + 'Pct'),
              e.get('netReturn' + label + 'Pct'),
              (e.get('frozenOutcomes') or {}).get(label)) for e in events]
    return _sha256(sorted(items, key=lambda x: (str(x[0]), str(x[1]))))


def run_cohort(existing, day_seals, stocks, candidates, day, generated, calendar,
               version=VERSION, *, quote_coverage_ok=False):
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
                               barVolumeUnit=stocks.get(r['market'] + r['code'], {}).get('volumeUnit', 'unverified'),
                               barVolumeVerifiedFrom=stocks.get(r['market'] + r['code'], {}).get('volumeUnitVerifiedFrom'),
                               frozenOutcomes={}, researchOnly=True))
            seen.add(key)
        partition[day]['eventDigest'] = _event_digest(
            [e for e in events if e.get('date') == day and e.get('signalRulesVersion') == version])
    elif existing_seal is not None:
        previous = {(e.get('market'), e.get('code')) for e in events
                    if e.get('date') == day and e.get('signalRulesVersion') == version}
        rejected_rerun = len(set(keys) - previous)

    cohort = [e for e in events if e.get('signalRulesVersion') == version]
    tampered_days = {e.get('date') for e in cohort if e.get('date') not in partition}
    legacy_seals_without_digest = 0
    legacy_mature_outcomes_without_seal = 0
    frozen_inputs_changed = []
    for sealed_day, seal in partition.items():
        if not isinstance(seal, dict):
            tampered_days.add(sealed_day)
            continue
        expected_digest = seal.get('eventDigest')
        if not expected_digest:
            legacy_seals_without_digest += 1
            # Cannot reconstruct a historical signal receipt from today's
            # files. Preserve the old research rows but quarantine returns.
            tampered_days.add(sealed_day)
            continue
        sealed_events = [e for e in cohort if e.get('date') == sealed_day]
        if len(sealed_events) != seal.get('signalCount') or _event_digest(sealed_events) != expected_digest:
            tampered_days.add(sealed_day)
        # A correct entry fingerprint alone cannot protect edited mature returns.
        # Every completed horizon must carry its own locally persisted checksum.
        outcome_digests = seal.get('outcomeDigests', {})
        if not isinstance(outcome_digests, dict):
            tampered_days.add(sealed_day)
            continue
        for h in HORIZONS:
            label = str(h)
            mature_count = sum(label in (e.get('frozenOutcomes') or {}) for e in sealed_events)
            if label in outcome_digests:
                if (mature_count != len(sealed_events) or
                        _outcome_digest(sealed_events, h) != outcome_digests[label]):
                    tampered_days.add(sealed_day)
            elif mature_count:
                # Old already-mature cohorts did not seal outcomes: do not
                # backfill their checksums and claim they were always proven.
                legacy_mature_outcomes_without_seal += mature_count
                tampered_days.add(sealed_day)
        if any(key not in {str(h) for h in HORIZONS} for key in outcome_digests):
            tampered_days.add(sealed_day)
    index = {d: i for i, d in enumerate(days)} if days else {}
    for e in cohort:
        frozen = dict(e.get('frozenOutcomes') or {})
        # Tampered seals must never be silently used to freeze new outcomes.
        if not days or e['date'] not in index or e['date'] in tampered_days:
            continue
        i = index[e['date']]
        stock = stocks.get(e['market'] + e['code'], {})
        original_bars = [b for b in stock.get('bars', [])
                         if isinstance(b, (list, tuple)) and len(b) >= 6
                         and isinstance(b[0], str) and b[0] <= day]
        bars = {b[0]: b for b in original_bars}
        for h in HORIZONS:
            label = str(h)
            if label in frozen:
                # Keep original values fixed, but surface later quote changes
                # instead of silently pretending the source never changed.
                if len(days) - i - 1 >= h and e['date'] in bars:
                    window = days[i+1:i+1+h]
                    original_hash = frozen[label].get('inputDigest') if isinstance(frozen[label], dict) else None
                    if original_hash and original_hash != _sha256([bars.get(d) for d in [e['date'], *window]]):
                        frozen_inputs_changed.append((e['date'], e['market'], e['code'], h))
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
            elif (e.get('barVolumeUnit') != 'lots' or stock.get('volumeUnit') != 'lots'
                  or not e.get('barVolumeVerifiedFrom')
                  or e.get('barVolumeVerifiedFrom') > e['date']):
                status = 'volumeUnitUnverified'
            elif e['date'] not in bars:
                status = 'signalBarMissing'
            elif any(d not in bars for d in window):
                status = 'missingSessionUnclassified'
            elif (len([b for b in original_bars if e['date'] <= b[0] <= window[-1]]) !=
                  len({b[0] for b in original_bars if e['date'] <= b[0] <= window[-1]})):
                status = 'duplicateSessionUnresolved'
            elif [b[0] for b in original_bars if e['date'] <= b[0] <= window[-1]] != sorted(
                    b[0] for b in original_bars if e['date'] <= b[0] <= window[-1]):
                status = 'unorderedSessionUnresolved'
            elif any(not isinstance(bars[d][5], (int, float)) or bars[d][5] <= 0 for d in window):
                status = 'zeroVolumeOrSuspendedUnclassified'
            elif not all(_valid_bar(bars[d]) for d in [e['date'], *window]):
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
                           volumeUnit='lots', executionModel='one-lot-at-next-open-5pct-volume-cap-research')
            frozen[label] = payload
        e['frozenOutcomes'] = frozen
    # All signals for one seal mature on the same exchange session. Persist a
    # *single digest per horizon/day* (not hundreds of per-stock hashes).
    for sealed_day, seal in partition.items():
        if sealed_day in tampered_days or not isinstance(seal, dict):
            continue
        sealed_events = [e for e in cohort if e.get('date') == sealed_day]
        if not sealed_events:
            continue
        checksums = seal.setdefault('outcomeDigests', {})
        for h in HORIZONS:
            label = str(h)
            if label not in checksums and all(label in (e.get('frozenOutcomes') or {}) for e in sealed_events):
                checksums[label] = _outcome_digest(sealed_events, h)
    summary = dict(version=version, asOf=day, researchOnly=True, calendarReady=bool(days),
                   quoteCoverageReady=bool(quote_coverage_ok),
                   acceptedNewDaySeal=is_new_seal, daySealed=day in partition,
                   sealedZeroSignalDays=sum(isinstance(x, dict) and x.get('signalCount') == 0 for x in partition.values()),
                   sealedDayIntegrityViolations=sorted(tampered_days),
                   sealedLegacyDaysWithoutDigest=legacy_seals_without_digest,
                   legacyMatureOutcomesWithoutSeal=legacy_mature_outcomes_without_seal,
                   frozenSourceCorrectionCount=len(frozen_inputs_changed),
                   frozenSourceCorrectionExamples=[dict(date=d, market=m, code=c, horizon=h)
                                                   for d,m,c,h in frozen_inputs_changed[:8]],
                   rejectedSameDayLateSignals=rejected_rerun,
                   cohortRecorded=len(cohort), previousRulesSignals=len(events) - len(cohort),
                   publicationVerified=False, adjustedCorporateActionCoverageVerified=False,
                   portfolioPerformanceVerified=False,
                   barVolumeUnitPolicy='lots-verified-in-current-stock-metadata-or-unresolved',
                   warning='研究紀錄：歷史權息、證券主檔/停牌、公開發布時間與委託成交未證實；不得聲稱勝率或組合績效。')
    correction_keys = set(frozen_inputs_changed)
    for h in HORIZONS:
        outcomes = Counter('sealIntegrityViolated' if e.get('date') in tampered_days
                           else 'sourceRevisionUnresolved' if (e.get('date'), e.get('market'), e.get('code'), h) in correction_keys
                           else e.get('status' + str(h), 'pending') for e in cohort)
        vals = [e.get('netReturn' + str(h) + 'Pct') for e in cohort
                if e.get('date') not in tampered_days
                and (e.get('date'), e.get('market'), e.get('code'), h) not in correction_keys
                and e.get('status' + str(h)) == 'evaluated'
                and e.get('netReturn' + str(h) + 'Pct') is not None]
        summary['outcomes' + str(h)] = dict(outcomes)
        summary['sample' + str(h)] = len(vals)
        summary['conditionalNetAverage' + str(h)] = round(sum(vals) / len(vals), 2) if len(vals) >= 30 else None
        # A conditional sample is not the all-signals win rate.
        summary['netWinRate' + str(h)] = None
        summary['netAvgReturn' + str(h)] = None
    return summary, events, seals

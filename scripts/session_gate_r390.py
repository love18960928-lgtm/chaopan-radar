"""R390 EOD *reference-calendar* quality gate for published breakout claims.

Does not classify missing bars as holidays, IPOs, suspensions or delistings.
Taiwan index dates are only a shared reference calendar, NOT an independent
securities master. Only an actually detected problem is described as a problem.
Historical prices remain available for chart review, but uncertain signals are
not published as confirmed breakouts / candidate-cohort entries.
"""
from __future__ import annotations
from collections import Counter
from research_cohort_r387 import _calendar, _valid_bar

WINDOW = 120


def inspect_stock_sessions(stock, reference_dates, asof, window=WINDOW):
    """Validate 120 reference-market days, including *today*, without mutation.

    The missing cause is intentionally unknown. `ok` means reference dates and
    OHLCV are present, NOT that split/dividend/security-master data are verified.
    """
    if not reference_dates or reference_dates[-1] != asof:
        return dict(status='referenceCalendarUnverified')
    if len(reference_dates) < window:
        return dict(status='referenceCalendarInsufficient', available=len(reference_dates))
    expected = reference_dates[-window:]
    expected_set = set(expected)
    raw = stock.get('bars') or []
    rows = [b for b in raw if isinstance(b,(list,tuple)) and b and
            isinstance(b[0],str) and b[0] in expected_set]
    future = sum(isinstance(b,(list,tuple)) and b and isinstance(b[0],str)
                 and b[0] > asof for b in raw)
    offcalendar = sum(isinstance(b,(list,tuple)) and b and isinstance(b[0],str)
                      and expected[0] <= b[0] <= asof and b[0] not in expected_set
                      for b in raw)
    observed = {b[0] for b in rows}
    missing = [d for d in expected if d not in observed]
    first_seen = min(observed) if observed else None
    initial_gap = sum(first_seen is None or d < first_seen for d in missing)
    internal_missing = len(missing) - initial_gap
    duplicates = len(rows) - len(observed)
    unordered = [b[0] for b in rows] != sorted(b[0] for b in rows)
    invalid = sum(not _valid_bar(b) for b in rows)
    if not missing and not duplicates and not unordered and not invalid and not future and not offcalendar:
        return dict(status='ok')
    # Do not assert one root cause if multiple data integrity defects coexist.
    return dict(status=('futureBarDetected' if future else
                        'offCalendarBarDetected' if offcalendar else
                        'duplicateOrUnorderedBar' if duplicates or unordered else
                        'invalidOHLCV' if invalid else
                        'missingSessionsUnclassified' if internal_missing else 'insufficientReferenceHistory'),
                missingCount=len(missing), initialUnobservedSessions=initial_gap,
                internalMissingSessions=internal_missing,
                firstMissingDate=missing[0] if missing else None,
                invalidCount=invalid, duplicateCount=duplicates,
                futureBarCount=future, offCalendarBarCount=offcalendar,
                outOfOrder=unordered)


def gate_universe_sessions(rows, stocks, calendar, asof, *, window=WINDOW):
    """Mutate generated *publication rows* only, not the historical source.

    This is a post-structure safety gate. The chart remains observational; a
    known unclassified gap must not become a confirmed breakout or score. The
    canonical pool is constructed AFTER this gate by the caller.
    """
    reference_dates = _calendar(calendar, asof)
    counts = Counter()
    examples = []
    for row in rows:
        key = (row.get('market') or '') + (row.get('code') or '')
        check = inspect_stock_sessions(stocks.get(key, {}), reference_dates, asof, window)
        status = check['status']
        counts[status] += 1
        if status == 'ok':
            continue
        if len(examples) < 12:
            examples.append({'code':row.get('code'),'market':row.get('market'), **check})
        # Persist small, explicit uncertainty; never label this as a bearish
        # technical event. Preserve bars and chart evidence for manual review.
        row['sessionGateStatus'] = status
        row['rawSignalBlockedBySession'] = True
        row['priceConfirmed'] = False
        row['confirmed'] = False
        row['preLaunch'] = False
        row['followStatus'] = None
        row['tags'] = []
        row['unifiedScore'] = None
        row['opportunityScore'] = None
        row['unifiedStage'] = '交易日資料待核對'
        row['entryReadiness'] = '資料待核對'
        row['decision'] = '資料待核對'
        row['riskLevel'] = 'unknown'
        row['riskStatus'] = '交易日資料待核對（非空頭訊號）'
        row['riskReasons'] = ['交易日資料缺漏、重複或不合法；尚不能認定突破與均線連續性']
        structure = row.get('structureV23')
        if isinstance(structure, dict):
            row['structureV23'] = {**structure,'priceBreakout':False,
                                   'volumeBreakout':False,
                                   'rawSignalBlockedBySession':True}
    return {'asOf':asof,'windowReferenceSessions':window,
            'stockRowsChecked':len(rows),'statusCounts':dict(counts),
            'blockedCount':len(rows)-counts['ok'], 'examples':examples,
            'independentSecuritiesMasterVerified':False,
            'corporateActionsVerified':False,
            'policy':'缺日原因未確認，圖表僅觀察；已知缺漏不進候選或研究績效。參考交易日完整不代表正式停牌/上市主檔驗證。'}

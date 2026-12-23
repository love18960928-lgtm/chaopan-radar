"""R388 60-session data-integrity audit. It does not infer suspension, IPO or delisting.

EOD index dates are a *reference*, not an independent securities master or proof
that a particular OTC security was listed/open every session. Unknown stays unknown.
Only compact counts/examples are published to keep the mobile JSON small.
"""
from __future__ import annotations
from collections import Counter
from research_cohort_r387 import _calendar, _valid_bar


def audit_session_continuity(stocks, calendar, asof, *, lookback=60, max_examples=12):
    dates = _calendar(calendar, asof)
    if not dates:
        return dict(asOf=asof, status='invalidCalendar', independentMasterVerified=False,
                    registryVerified=False, completeSessionCount=0, stockCount=0,
                    missingSessionCases=0, zeroVolumeCases=0, invalidOHLCases=0,
                    missingVolumeUnitStocks=0, examples=[])
    window = dates[-lookback:]
    counts = Counter()
    examples = []
    for stock in stocks.values():
        if stock.get('market') not in ('上市', '上櫃'):
            continue
        rows = stock.get('bars') or []
        if not rows:
            counts['noHistory'] += 1
            continue
        valid_rows = [b for b in rows if isinstance(b, (list, tuple)) and b
                      and isinstance(b[0], str) and b[0] <= asof]
        indexed = {b[0]: b for b in valid_rows}
        if not indexed:
            counts['noHistory'] += 1
            continue
        counts['stockCount'] += 1
        if stock.get('volumeUnit') != 'lots':
            counts['missingVolumeUnitStocks'] += 1
        first = min(indexed)
        observed_range = [d for d in window if d >= first]
        # Dictionary indexing otherwise hides duplicate daily bars. Preserve
        # compact audit counts without duplicating the full historical rows.
        raw_dates = [b[0] for b in valid_rows if b[0] in observed_range]
        duplicates = len(raw_dates) - len(set(raw_dates))
        unordered = raw_dates != sorted(raw_dates)
        if duplicates:
            counts['duplicateDateStocks'] += 1
            counts['duplicateDateCases'] += duplicates
        if unordered:
            counts['outOfOrderStocks'] += 1
        # A bar today is not proof a formerly missing day had no exchange session.
        missing = [d for d in observed_range if d not in indexed]
        zero = [d for d in observed_range if d in indexed and
                (len(indexed[d]) < 6 or not isinstance(indexed[d][5], (int, float)) or indexed[d][5] <= 0)]
        invalid = [d for d in observed_range if d in indexed and not _valid_bar(indexed[d]) and d not in zero]
        if missing:
            counts['stocksWithUnclassifiedGaps'] += 1
            counts['missingSessionCases'] += len(missing)
        if zero:
            counts['zeroVolumeCases'] += len(zero)
        if invalid:
            counts['invalidOHLCases'] += len(invalid)
        if len(examples) < max_examples and (missing or zero or invalid or duplicates or unordered):
            examples.append(dict(market=stock.get('market'), code=stock.get('code'),
                                 missing=len(missing), zeroVolume=len(zero), invalidOHLC=len(invalid),
                                 duplicateDate=duplicates, outOfOrder=unordered,
                                 reason='unclassified: may be suspension/listing/data-provider omission; duplicates require source audit'))
    result = dict(asOf=asof, status='unverified-no-independent-master',
                  independentMasterVerified=False, registryVerified=False,
                  completeSessionCount=len(window), **dict(counts), examples=examples)
    for key in ('stockCount', 'stocksWithUnclassifiedGaps', 'missingSessionCases',
                'zeroVolumeCases', 'invalidOHLCases', 'missingVolumeUnitStocks',
                'duplicateDateStocks', 'duplicateDateCases', 'outOfOrderStocks', 'noHistory'):
        result.setdefault(key, 0)
    result['performanceEligible'] = False
    return result

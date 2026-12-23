"""Merge complete deterministic shards of offline, research-only prefix replay.

Never merges runs from different data, rule code, date windows or selected
universe. It creates a research event list ONLY: not investment performance.
"""
import argparse
import json
from pathlib import Path

FIELDS = ('start', 'end', 'maxStocks', 'shardCount', 'globalSampledStocks',
          'fullHistoricalArchiveRequested', 'sourceFingerprint', 'modelFingerprint')
COUNTERS = ('scans', 'missingSessions', 'excludedDueToUnclassified120SessionGaps',
            'excludedDueToInsufficientCalendarWarmup',
            'excludedDueToInvalidOrZeroVolumeSessions', 'confirmedEvents')


def merge_reports(reports):
    if not reports or not isinstance(reports, list):
        raise ValueError('At least one explicit shard report is required')
    baseline = reports[0]
    if not all(baseline.get(k) for k in ('sourceFingerprint', 'modelFingerprint')):
        raise ValueError('Shards lack source/rule fingerprints; cannot merge safely')
    count = baseline.get('shardCount')
    if not isinstance(count, int) or count <= 0 or len(reports) != count:
        raise ValueError('Missing or excess shards in merge')
    indexes = set()
    merged = []
    problems = []
    for report in reports:
        if not all(report.get(k) == baseline.get(k) for k in FIELDS):
            raise ValueError('Mixed as-of date, universe, data source, or model code')
        index = report.get('shardIndex')
        if not isinstance(index, int) or not 0 <= index < count or index in indexes:
            raise ValueError('Duplicate or invalid shard index')
        indexes.add(index)
        if report.get('confirmedEvents') != len(report.get('events', [])):
            raise ValueError('Truncated shard events')
        merged.extend(report.get('events', []))
        problems.extend(report.get('timingViolations', []))
    if indexes != set(range(count)):
        raise ValueError('Shard indexes are not complete')
    if sum(r.get('sampledStocks', -1) for r in reports) != baseline.get('globalSampledStocks'):
        raise ValueError('Stock shards do not cover the same selected universe')
    eventkeys = [(e['date'], e['market'], e['code']) for e in merged]
    if len(eventkeys) != len(set(eventkeys)):
        raise ValueError('Historical events duplicated between shards')
    result = {k: baseline[k] for k in FIELDS}
    result.update({key: sum(r.get(key, 0) for r in reports) for key in COUNTERS})
    result.update(shardIndexes=sorted(indexes), sampledStocks=baseline['globalSampledStocks'],
                  events=sorted(merged,key=lambda x:(x['date'],x['market'],x['code'])),
                  timingViolations=problems, researchOnly=True, winRate=None,
                  publicationVerified=False, companyActionsVerified=False,
                  missingListingSuspensionRegistry=True, oosValidated=False,
                  warning='多 shard 逐日前瞻研究事件已合併；不含權息/主檔/發布證據，不能宣稱交易績效。')
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('shards', nargs='+', help='all numbered shard JSON files')
    ap.add_argument('--output', required=True)
    args = ap.parse_args()
    reports = [json.loads(Path(p).read_text(encoding='utf-8')) for p in args.shards]
    report = merge_reports(reports)
    Path(args.output).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('events', 'timingViolations')},ensure_ascii=False,indent=2))
    if report['timingViolations']:
        raise SystemExit(2)

if __name__ == '__main__':
    main()

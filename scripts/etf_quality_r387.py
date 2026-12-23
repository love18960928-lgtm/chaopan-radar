"""Post-enrichment ETF metadata QA. No dividend or missing date is guessed."""
import argparse
import datetime as dt
import json
from pathlib import Path


def _iso(s):
    try:
        return isinstance(s,str) and dt.date.fromisoformat(s).isoformat() == s
    except ValueError:
        return False


def annotate(doc):
    if doc.get('kind') != 'etf-official-eod' or doc.get('schema') != 1:
        raise ValueError('ETF schema mismatch')
    day = doc.get('asOf')
    if not _iso(day):
        raise ValueError('ETF asOf date invalid')
    previous = set(doc.get('r387Warnings') or [])
    warnings = [w for w in (doc.get('warnings') or []) if w not in previous]
    new_warnings = []
    seen = set()
    for row in doc.get('rows') or []:
        code = row.get('code')
        if code in seen or not code:
            raise ValueError('duplicate or blank ETF code')
        seen.add(code)
        detail = row.get('distributionDetail') or {}
        history = detail.get('history') or []
        last = detail.get('latest') or {}
        pending = detail.get('nextExPending')
        if row.get('dividends') is None:
            new_warnings.append(f'{code} 配息完整性尚未驗證（dividends 缺資料）')
        if not history and not last:
            new_warnings.append(f'{code} 配息歷史未取得；不得宣稱已完整還原')
        if detail.get('conflictDates'):
            new_warnings.append(f'{code} 配息來源日期或金額衝突')
        if pending is not None:
            if not _iso(pending):
                new_warnings.append(f'{code} 未確認除息日格式錯誤')
            elif pending <= day:
                new_warnings.append(f'{code} 未核對除息日 {pending} 已早於或等於 {day}；不得當未來配息')
                row['distributionDateStatus'] = 'pastPendingUnverified'
        if last and _iso(last.get('exDate')) and last['exDate'] < day[:7] + '-01':
            row['distributionFreshness'] = 'historicOnly'
            new_warnings.append(f'{code} 最近已知配息僅為歷史事件；新配息尚未核對')
        if row.get('latestDate') != day:
            new_warnings.append(f'{code} ETF 行情落後於資料最新日')
        row['corporateActionCoverage'] = 'partial-not-complete-adjusted-ohlcv'
    doc['r387Warnings'] = list(dict.fromkeys(new_warnings))
    doc['warnings'] = list(dict.fromkeys(warnings + doc['r387Warnings']))
    doc['distributionVerification'] = dict(asOf=day, status='partial',
            missingFullHistory=True, missingSecuritiesMaster=True,
            warningCount=len(doc['warnings']))
    return doc


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('path', nargs='?', default='data/etf-daily.json')
    args = ap.parse_args(argv)
    p = Path(args.path)
    doc = annotate(json.loads(p.read_text(encoding='utf-8')))
    tmp = p.with_suffix(p.suffix + '.qa.tmp')
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(p)
    print('R387 ETF metadata warnings', len(doc['warnings']), 'rows', len(doc['rows']))
    for warning in doc['warnings'][:16]:
        print('::warning::', warning)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

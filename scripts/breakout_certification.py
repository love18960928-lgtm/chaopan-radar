"""Conservative EOD-only breakout certification. No invented missing market data."""
import math
import re
import datetime as dt


def finite(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError, OverflowError):
        return None


def certify_row(row):
    """Mutates an existing universe row. Never manufactures a breakout event."""
    if not isinstance(row, dict):
        return row
    for key in ('breakoutEvent','continuationEligible','breakoutQuality','breakoutQualityReasons',
                'abovePrevHigh','breakoutVolumeRatio20','breakoutCloseLocation','breakoutUpperWickRatio'):
        row.pop(key, None)
    seq = row.get('breakoutSequence')
    if not isinstance(seq, dict):
        return row  # malformed event metadata is not a valid breakout
    phase = seq.get('phase')
    # structure_v25 reports day 3+ as 'follow', while the frontend has
    # distinct third/fourth groups. Only map genuine FIRST historical events;
    # reclaim-follow must never become a new breakout.
    cycle = row.get('cycle')
    if phase == 'follow' and isinstance(cycle, dict) and cycle.get('firstHistoricalBreakout') is True:
        days = cycle.get('daysSinceFirst')
        if type(days) is int and days == 2:
            phase = 'third'
        elif type(days) is int and days == 3:
            phase = 'fourth'
    if phase not in ('first', 'second', 'third', 'fourth', 'fourth_plus'):
        return row
    bars = row.get('bars')
    if not isinstance(bars, (list, tuple)):
        return row
    level = finite(seq.get('level'))
    if level is None or level <= 0 or not isinstance(bars, (list, tuple)) or not bars:
        return row
    if not isinstance(bars[-1], (list, tuple)) or len(bars[-1]) < 6 or not isinstance(row.get('date'), str) or bars[-1][0] != row['date']:
        return row  # missing source data must remain pending
    # R374: certifying the last candle alone can revive an already failed event.
    # Require one explicit event date and phase, then inspect its whole path.
    if row.get('possiblePriceAdjustment') is True:
        return row
    initial = seq.get('initialDate')
    if not isinstance(initial, str) or not initial:
        return row
    starts = [i for i, bar in enumerate(bars)
              if isinstance(bar, (list, tuple)) and bar and bar[0] == initial]
    if len(starts) != 1:
        return row
    start = starts[0]
    days = len(bars) - start
    expected = {'first': 1, 'second': 2, 'third': 3, 'fourth': 4}.get(phase)
    if start < 20 or (expected is not None and days != expected) or (phase == 'fourth_plus' and days < 4):
        return row
    def supplied(obj, key):
        return isinstance(obj, dict) and obj.get(key) is not None and obj.get(key) != ''
    if isinstance(cycle, dict):
        for key in ('initialDate', 'eventDate'):
            if supplied(cycle, key) and cycle[key] != initial:
                return row
        if supplied(cycle, 'level'):
            other = finite(cycle['level'])
            if other is None or abs(other-level)>1e-8*max(1,level):
                return row
    for obj in (seq, cycle):
        if supplied(obj, 'daysSinceFirst'):
            age = finite(obj['daysSinceFirst'])
            if age is None or age != days-1:
                return row
    sample = bars[start-20:]
    if not all(isinstance(b, (list, tuple)) and len(b) >= 6 for b in sample):
        return row
    dates = [b[0] for b in sample]
    if any(not isinstance(d,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',d) for d in dates):
        return row
    if dates != sorted(set(dates)):
        return row
    try:
        for d in dates: dt.date.fromisoformat(d)
    except ValueError:
        return row
    candles = [tuple(finite(b[j]) for j in range(1,6)) for b in sample]
    for bo,bh,bl,bc,bv in candles:
        if any(v is None for v in (bo,bh,bl,bc,bv)) or bl<=0 or bh<max(bo,bc) or min(bo,bc)<bl or bv<0:
            return row
    # Prior 20 sessions may contain actual zero volumes, but an event candle
    # must have traded. Unknown/zero cannot establish a breakout or its age.
    if any(x[4]<=0 for x in candles[20:]):
        return row
    first=candles[20]
    if supplied(seq,'firstClose'):
        v=finite(seq['firstClose'])
        if v is None or abs(v-first[3])>1e-8*max(1,first[3]):
            return row
    if supplied(seq,'firstVolumeLots'):
        v=finite(seq['firstVolumeLots'])
        if v is None or v<=0 or abs(v-first[4])>.500001:
            return row
    o,hi,lo,close,volume=candles[-1]
    prev_high=candles[-2][1]
    volumes=[x[4] for x in candles[-21:-1]]
    avg_volume=sum(volumes)/20
    if avg_volume<=0:
        return row
    row_close=finite(row.get('close'))
    if row_close is None or abs(row_close-close)>max(.00001,abs(close)*.000001):
        return row
    # Keep the verified identity even when this original event failed, so
    # downstream cards can preserve historical failure instead of inventing a new event.
    row['breakoutEvent']={'level':level,'initialDate':initial,'source':'breakoutSequence'}
    candle_range = hi - lo
    close_location = (close-lo)/candle_range if candle_range > 0 else 0.5
    upper_wick = (hi-max(o,close))/candle_range if candle_range > 0 else 0.0
    ratio = volume/avg_volume
    row['abovePrevHigh'] = close > prev_high  # close, not intraday high
    row['breakoutVolumeRatio20'] = round(ratio, 3)
    row['breakoutCloseLocation'] = round(close_location, 3)
    row['breakoutUpperWickRatio'] = round(upper_wick, 3)
    # Match the frontend's strict event semantics. An equal close after the
    # first candle is a touch, not a breach; an intraday wick does not by itself fail it.
    failures=[]
    if candles[19][3]>level or first[3]<=level:
        failures.append('原事件非首次收盤突破固定頸線')
    for j,bar in enumerate(candles[21:],start=21):
        if bar[3]<level:
            failures.append('原事件曾收盤跌破固定頸線（'+dates[j]+'）')
            break
    for j,bar in enumerate(candles[21:],start=21):
        if bar[3]<first[2]:
            failures.append('原事件曾收盤跌破首次突破K棒低點（'+dates[j]+'）')
            break
    if failures:
        row['continuationEligible']=False
        row['breakoutQuality']='invalid'
        row['breakoutQualityReasons']=failures
        return row
    reasons = []
    if close_location < 0.65: reasons.append('收盤位置未達K棒上方35%')
    if upper_wick > 0.30: reasons.append('上影線超過K棒30%')
    if ratio < 1.2: reasons.append('成交量低於20日均量1.2倍')
    if phase != 'first' and close <= prev_high: reasons.append('未收盤突破昨日高點')
    eligible = not reasons
    row['continuationEligible'] = eligible
    row['breakoutQuality'] = 'strong' if eligible else 'watch'
    row['breakoutQualityReasons'] = reasons or ['量價與固定頸線條件通過']
    return row


def certify_universe(universe):
    if not isinstance(universe, dict):
        return universe
    rows = universe.get('rows')
    if not isinstance(rows, list):
        return universe
    for row in rows:
        certify_row(row)
    return universe

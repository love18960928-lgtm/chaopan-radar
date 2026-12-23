"""R385 research boundaries: known reference adjustments, canonical pool, audit."""
import datetime as dt
import math
import re

def _number(x):
    v=float(str(x).replace(',',''))
    if not math.isfinite(v) or v<=0:raise ValueError('nonpositive price')
    return v

def parse_twse_actions(payload, day):
    """Strict TWT49U named columns. NOT proof of complete corporate actions."""
    if payload.get('stat')!='OK':raise ValueError('unverified action response')
    fields=payload.get('fields',[])
    names=['資料日期','股票代號','除權息前收盤價','除權息參考價','權/息']
    idx=[fields.index(k) for k in names]
    result={}
    if not isinstance(payload.get('data'),list):raise ValueError('missing rows')
    for row in payload['data']:
        stamp,code,previous,reference,kind=[str(row[i]).strip() for i in idx]
        parts=re.split(r'[/\-年月日]+',stamp.rstrip('日'))
        if len(parts)!=3:raise ValueError('invalid action date')
        y,m,d=map(int,parts)
        if y<1911:y+=1911
        if dt.date(y,m,d).isoformat()!=day:raise ValueError('wrong action date')
        if code in result:raise ValueError('duplicate action')
        if kind not in ('息','權','權息','權息同時','除息','除權','除權息'):raise ValueError('unknown action kind')
        result[code]={'date':day,'source':'TWSE TWT49U','kind':kind,'previousClose':_number(previous),'referencePrice':_number(reference)}
    return result

def adjust_known_prices(bars, actions):
    """Reference-factor adjusted OHLC, never adjust volume by cash dividend.
    Return no adjusted series if a known event cannot be reconciled.
    Partial observations do NOT establish full corporate-action coverage.
    """
    out=[list(b) for b in bars]
    index={b[0]:i for i,b in enumerate(bars)}
    used=[]
    for a in sorted(actions,key=lambda x:x['date'],reverse=True):
        i=index.get(a['date'])
        if i is None or i==0:continue
        previous=_number(a['previousClose']);reference=_number(a['referencePrice'])
        if not math.isclose(float(bars[i-1][4]),previous,abs_tol=.011,rel_tol=0):
            return None,used
        factor=reference/previous
        for b in out[:i]:
            for j in range(1,5):b[j]*=factor
        used.append(a['date'])
    return out,used

def annotate_actions(rows, stocks, asof):
    for r in rows:
        r['volumeUnit']='lots'
        r['volumePrecision']='decimalLots'
        stock=stocks.get(r['market']+r['code'],{})
        actions=[a for a in stock.get('knownCompanyActions',[]) if a['date']<=asof]
        bars=r.get('bars') or []
        # Only events inside the displayed history affect this raw observation.
        relevant=[a for a in actions if bars and bars[0][0]<a['date']<=bars[-1][0]]
        r['knownCompanyActions']=relevant
        r['corporateActionCoverage']='partial' if relevant else 'unverified'
        if relevant:
            adjusted,used=adjust_known_prices(bars,relevant)
            r['referenceAdjustmentDates']=used
            if adjusted is not None and len(used)==len(relevant):
                r['knownReferenceAdjustment']={'basis':'partial-reference-factor-not-total-return',
                    'ma':{str(n):round(sum(b[4] for b in adjusted[-n:])/n,4) for n in (5,10,20,60,120) if len(adjusted)>=n},
                    'events':[{'date':a['date'],'referenceFactor':a['referencePrice']/a['previousClose']} for a in relevant]}
            else:r['knownReferenceAdjustment']=None
            r['possiblePriceAdjustment']=True
            r['rawSignalBlockedByAction']=True
            r['priceConfirmed']=False
            r['preLaunch']=False
            r['continuationEligible']=False
            r['breakoutQuality']='unverified'
            r['breakoutQualityReasons']=['已知權息事件；未完整還原']
            r['structureV23']={**(r.get('structureV23') or {}),'priceBreakout':False,'volumeBreakout':False,'rawSignalBlockedByAction':True}
            r['tags']=[]
            r['riskFirst']=True
            r['riskFlags']=list(r.get('riskFlags') or [])+['已知除權息；完整還原未驗證，原始價格訊號暫停']
            r['unifiedStage']='權息待核對／原價訊號暫停'
            r['unifiedScore']=None
            r['riskStatus']='權息待核對'
            r['entryReadiness']='權息待核對'
            r['decision']='權息待核對'
        else:r['rawSignalBlockedByAction']=False

def canonical_pool(snapshot, rows):
    legacy={(r['market'],r['code']):r for r in snapshot.get('candidates',[])}
    pool=[]
    for r in rows:
        if r.get('rawSignalBlockedByAction') or r.get('rawSignalBlockedBySession') or r.get('date')!=snapshot['asOf']:continue
        tags=r.get('tags') or []
        if not (r.get('priceConfirmed') or r.get('preLaunch') or r.get('followStatus')=='突破續強' or 'near' in tags or 'volume' in tags or 'limit' in tags):continue
        c={**legacy.get((r['market'],r['code']),{}),**r}
        c['launchRank']=5 if r.get('priceConfirmed') else 4 if (r.get('breakoutSequence') or {}).get('phase') in ('second','third','fourth') else 3 if r.get('preLaunch') else 2 if 'near' in tags else 1
        c['legacyDiagnosticScore']=r.get('score')
        c['score']=r.get('unifiedScore')
        c['confirmed']=c['volumeConfirmed']=bool((r.get('structureV23') or {}).get('volumeBreakout'))
        c['breakoutDate']=(r.get('cycle') or {}).get('initialDate')
        pool.append(c)
    pool.sort(key=lambda c:(c['launchRank'],c.get('unifiedScore') if c.get('unifiedScore') is not None else -1,c.get('lots') or 0),reverse=True)
    snapshot['candidates']=pool
    snapshot['candidateCount']=len(pool)
    snapshot['counts']={tag:sum(tag in (c.get('tags') or []) for c in pool) for tag in ('first','prep','near','volume','limit','follow')}
    snapshot['priorityTop60']=[{'code':c['code'],'market':c['market'],'tradeScore':c.get('unifiedScore'),'status':c.get('unifiedStage')} for c in pool[:60]]
    snapshot['candidatePoolPolicy']='canonical universe tags; no legacy membership requirement; research only'
    return pool

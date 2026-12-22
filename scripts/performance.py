"""Forward-only diary of actual daily scanner signals; no retrospective winner picking.

The snapshot date may be unchanged across two intraday GitHub Actions runs.
Signals are inserted once per trading date; outcomes are computed only when a
subsequent valid day K has appeared in the locally saved historical series.
"""
# Illustrative full-cost model for ordinary TW shares: buy+sell fees 0.1425% each,
# sell-side transaction tax 0.3%, plus assumed 0.2% roundtrip slippage.
# Real broker rebates, ETFs and execution costs differ. No guaranteed fills.
MODEL_ROUNDTRIP_COST_PCT = 0.785


def update_diary(existing_events, allstocks, candidates, date, signal_rules_version=None):
    # Saved inside storage/history.json so existing GitHub Actions commit it atomically.
    events=list(existing_events)
    seen={(e['date'],e['market'],e['code'],e.get('signalRulesVersion')) for e in events}
    for c in candidates:
        if not c.get('priceConfirmed') or c['date']!=date:continue
        key=(date,c['market'],c['code'],signal_rules_version)
        if key in seen:continue
        events.append({'date':date,'market':c['market'],'code':c['code'],'name':c['name'],
                       'signalRulesVersion':signal_rules_version,
                       'signalClose':c['close'],'neck':c['neck'],'onePriceLimit':c.get('onePriceLimit',False),
                       'nextOpen':None,'return5Pct':None,'return10Pct':None,'return20Pct':None,'maxDrawdown10Pct':None})
        seen.add(key)
    for e in events:
        bars=(allstocks.get(e['market']+e['code']) or {}).get('bars',[])
        indexes={r[0]:i for i,r in enumerate(bars)}
        idx=indexes.get(e['date'])
        if idx is None or idx+1>=len(bars):continue
        nextbar=bars[idx+1]
        nex=float(nextbar[1]); e['nextOpen']=nex
        # Explicitly do NOT count locked limit-up as a reliably filled next-day opening trade.
        firstday_locked=abs(float(nextbar[2])-float(nextbar[3]))<.001 and abs(float(nextbar[4])-float(nextbar[1]))<.001
        e['fillableModel']=not firstday_locked
        if not e['fillableModel'] or nex<=0:continue
        for horizon in (5,10,20):
            if idx+horizon>=len(bars):continue
            # Event date is day 0; strategy assumes next opening, never the previous close.
            end_close=float(bars[idx+horizon][4])
            e[f'return{horizon}Pct']=round(100*(end_close/nex-1),2)
            e[f'netReturn{horizon}Pct']=round(e[f'return{horizon}Pct']-MODEL_ROUNDTRIP_COST_PCT,2)
        if idx+10<len(bars):
            low=min(float(bars[j][3]) for j in range(idx+1,idx+11))
            e['maxDrawdown10Pct']=round(min(0,100*(low/nex-1)),2)
    events=events[-2500:]
    cohort=[e for e in events if signal_rules_version is None or e.get('signalRulesVersion')==signal_rules_version]
    summary={'recorded':len(events),'notYetEvaluable':sum(e.get('nextOpen') is None for e in cohort),
             'evaluatedRulesVersion':signal_rules_version,'cohortRecorded':len(cohort),
             'legacyRecorded':sum(e.get('signalRulesVersion')!=signal_rules_version for e in events) if signal_rules_version else 0,
             'method':'僅自啟用後累積訊號；隔日開盤假設成交；淨報酬示意扣0.785%費稅及滑價，非實際成交績效。'}
    for horizon in (5,10,20):
        evaluated=[e[f'return{horizon}Pct'] for e in cohort if e.get(f'fillableModel') and e.get(f'return{horizon}Pct') is not None]
        summary[f'sample{horizon}']=len(evaluated)
        summary[f'winRate{horizon}']=round(100*sum(x>0 for x in evaluated)/len(evaluated),1) if len(evaluated)>=30 else None
        summary[f'avgReturn{horizon}']=round(sum(evaluated)/len(evaluated),2) if len(evaluated)>=30 else None
        net=[e[f'netReturn{horizon}Pct'] for e in cohort if e.get('fillableModel') and e.get(f'netReturn{horizon}Pct') is not None]
        summary[f'netWinRate{horizon}']=round(100*sum(x>0 for x in net)/len(net),1) if len(net)>=30 else None
        summary[f'netAvgReturn{horizon}']=round(sum(net)/len(net),2) if len(net)>=30 else None
    summary['warning']='同版規則前瞻追蹤，舊版事件不混入新版勝率；樣本不足30不顯示統計。尚未處理除權息、滑價差異、下市偏差與實際成交限制。'
    return summary,events

def modeled_fixed_stop(window, stop):
    """Research only: fixed neckline stop, 2R target from next opening.
    Stop first on same-bar ambiguity, gap through stop uses open.
    """
    try:
        stop=float(stop); entry=float(window[0][1])
    except (TypeError,ValueError,IndexError):return {'status':'noStop'}
    if not 0<stop<entry:return {'status':'invalidRisk'}
    target=entry+2*(entry-stop)
    for b in window:
        o,h,l,c=map(float,b[1:5])
        if h==l:return {'status':'lockedExitUnresolved'}
        if o<=stop:exit_price=o;reason='gapStop'
        elif o>=target:exit_price=target;reason='target'
        elif l<=stop:exit_price=stop;reason='stopFirst'
        elif h>=target:exit_price=target;reason='target'
        else:continue
        break
    else:exit_price=float(window[-1][4]);reason='timeExit'
    return {'status':'modeled','reason':reason,'exitDate':b[0],'entry':entry,'stop':stop,'target':target,
            'netReturnPct':round(100*(exit_price/entry-1)-MODEL_ROUNDTRIP_COST_PCT,2)}

def calendar_diary(existing, stocks, rows, day, generated, calendar, version="r383-calendar-research"):
    """Separate research series. Generation time cannot establish public delivery."""
    import datetime as dt
    from collections import Counter
    now=dt.datetime.fromisoformat(generated)
    local=now.astimezone(dt.timezone(dt.timedelta(hours=8)))
    dates=[b[0] for b in calendar.get('bars',[])]
    valid=(calendar.get('schema')=='chaopan-taiex-daily-v1' and calendar.get('missingMonths')==[]
           and dates and dates==sorted(set(dates)) and dates[-1]==calendar.get('asOf') and day in dates)
    events=[dict(e) for e in existing]
    cohort=[e for e in events if e.get('signalRulesVersion')==version]
    timely=local.date().isoformat()==day and local.hour>=14
    strict=version=='r385-calendar-research'
    if timely and not any(e['date']==day for e in cohort):
        seen=set()
        for r in rows:
            key=(r['market'],r['code'])
            if key in seen or r.get('date')!=day or not r.get('priceConfirmed'):continue
            seen.add(key)
            e=dict(date=day,market=key[0],code=key[1],name=r.get('name'),signalClose=r['close'],
                   signalRulesVersion=version,generatedAt=generated,publishedAt=None,
                   neck=((r.get('breakoutSequence') or {}).get('level') or r.get('neck')) if strict else r.get('neck'),onePriceLimit=r.get('onePriceLimit',False))
            events.append(e)
            cohort.append(e)
    index={d:i for i,d in enumerate(dates)} if valid else {}
    lookup={}
    summary=dict(recorded=len(events),cohortRecorded=len(cohort),legacyRecorded=len(events)-len(cohort),
                 evaluatedRulesVersion=version,calendarReady=bool(valid),researchOnly=True,
                 method='全市場確認訊號，依加權交易日計算，隔日開盤假設成交，扣除 0.785%。',
                 warning='未驗證實際發布時間、除權息與成交。不可視為自動名單或投資組合績效。')
    for e in cohort:
        key=e['market']+e['code']
        if key not in lookup:
            lookup[key]={b[0]:b for b in stocks.get(key,{}).get('bars',[]) if b[0]<=day}
        bars=lookup[key]
        i=index.get(e['date'])
        # Preserve completed measurements after the rolling OHLC window expires.
        if e.get('status20') and (not valid or e['date'] not in bars or i is None):
            e['recheckDeferred']=True
            continue
        e.pop('recheckDeferred',None)
        e.update(nextOpen=None,fillableModel=False,maxDrawdown10Pct=None)
        if strict:e['fixedStopResearch20']={'status':'notEvaluated'}
        for h in (5,10,20):
            field='status'+str(h)
            gross=f'return{h}Pct'
            net=f'netReturn{h}Pct'
            e[gross]=e[net]=None
            if i is None or e['date'] not in bars:
                e[field]='calendarOrSignalMissing'
                continue
            window=dates[i+1:min(i+h+1,index[day]+1)]
            first=bars.get(window[0]) if window else None
            if not window:e[field]='pending';continue
            if strict and any(e['date']<a['date']<=window[-1] for a in stocks.get(key,{}).get('knownCompanyActions',[])):
                e[field]='corporateActionUnresolved';continue
            if not first or first[1]<=0:e[field]='missingEntrySession' if strict else 'noEntry';continue
            if not first[5]:e[field]='noEntry';continue
            e['nextOpen']=first[1]
            if first[2]==first[3]:e[field]='locked';continue
            e['fillableModel']=True
            if len(window)<h:e[field]='pending';continue
            if any(d not in bars or not bars[d][5] or bars[d][4]<=0 for d in window):
                e[field]='missingSession'
                continue
            e[field]='evaluated'
            e[gross]=round(100*(bars[window[-1]][4]/first[1]-1),2)
            e[net]=round(e[gross]-MODEL_ROUNDTRIP_COST_PCT,2)
            if strict and h==20:e['fixedStopResearch20']=modeled_fixed_stop([bars[d] for d in window],e.get('neck'))
            if h==10:e['maxDrawdown10Pct']=round(min(0,100*(min(bars[d][3] for d in window)/first[1]-1)),2)
    summary['notYetEvaluable']=sum(e.get('nextOpen') is None for e in cohort)
    for h in (5,10,20):
        summary[f'outcomes{h}']=dict(Counter(e[f'status{h}'] for e in cohort))
        for col,win,avg in [('return','winRate','avgReturn'),('netReturn','netWinRate','netAvgReturn')]:
            v=[e[f'{col}{h}Pct'] for e in cohort if e[f'status{h}']=='evaluated']
            summary[f'sample{h}']=len(v)
            summary[win+str(h)]=round(100*sum(x>0 for x in v)/len(v),1) if len(v)>=30 else None
            summary[avg+str(h)]=round(sum(v)/len(v),2) if len(v)>=30 else None
    if strict:
        summary['method']='同版候選池確認訊號；按交易日，隔日開盤假設成交；僅研究，不是組合績效'
        summary['warning']='未驗證公開發布時間、完整權息及實際成交；缺失樣本保留，條件報酬不可當整體勝率。'
        summary['publicationVerified']=False
        summary['fixedStopResearch20Outcomes']=dict(Counter((e.get('fixedStopResearch20') or {}).get('status','notEvaluated') for e in cohort))
        for h in (5,10,20):
            mature=[e for e in cohort if e['date'] in index and index[day]-index[e['date']]>=h]
            vals=[e.get(f'netReturn{h}Pct') for e in mature if e.get(f'status{h}')=='evaluated']
            vals=[v for v in vals if v is not None]
            total=len(mature)
            wins=sum(v>0 for v in vals)
            known_no_entry=sum(e.get(f'status{h}') in ('noEntry','locked') for e in mature)
            unknown=total-len(vals)-known_no_entry
            summary[f'coverageAudit{h}']={'mature':total,'evaluated':len(vals),'modelNoEntry':known_no_entry,'unresolved':unknown,
                'calendarUnknown':sum(e['date'] not in index for e in cohort),
                'netPositiveSignalRateBoundsPct':[round(100*wins/total,2),round(100*(wins+unknown)/total,2)] if total else None}
            # No overall point estimate inferred by dropping unobservable events.
            summary[f'conditionalNetWinRate{h}']=summary[f'netWinRate{h}']
            summary[f'conditionalNetAvgReturn{h}']=summary[f'netAvgReturn{h}']
            if unknown or known_no_entry or summary[f'coverageAudit{h}']['calendarUnknown']:
                for col in ('winRate','avgReturn','netWinRate','netAvgReturn'):summary[col+str(h)]=None
    return summary,events

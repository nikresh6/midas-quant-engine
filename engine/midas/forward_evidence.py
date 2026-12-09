"""Prospective event observations, independent of simulated holdings.

Only newly committed actual decision sessions enter this cohort. Historical
archive studies cannot supply training or test observations. Outcomes use
adjusted IEX next-open to horizon-close prices and equal 10 bp entry/exit
costs for stock and SPY, not the raw-price portfolio accounting ledger.
"""
from datetime import date,datetime,timedelta
from math import isfinite
from zoneinfo import ZoneInfo
from . import alternative_alpha as alpha

VERSION='forward-event-v1'
HORIZONS=(1,5,10,20,60)
MAX_PENDING=5000
MAX_SYMBOLS=40
MAX_AGE_DAYS=150
MAX_LEARNING_ROWS=2500
NY=ZoneInfo('America/New_York')


def finite(v):return type(v) in (int,float) and isfinite(v)
def positive(v):return finite(v) and v>0


def initial():
    return {'version':VERSION,'pending':[],'learning_rows':[],
            'counts':{'admitted':0,'capacity_excluded':0,'invalid_excluded':0,'expired_events':0},
            'sources':{},'cohorts':{},'matched_horizons':{},'last_session':None,'last_resolution':None}


def bucket(state,source):
    return state['sources'].setdefault(source,{'admitted':0,'capacity_excluded':0,'invalid_excluded':0,
        'horizons':{str(h):{'resolved':0,'expired':0,'sum_excess':0.,'qualified_resolved':0,
                            'qualified_sum_excess':0.} for h in HORIZONS}})


def compact(entry):
    a=entry.get('source_assessment') or {}
    return {k:a.get(k) for k in ('version','source','opportunity_score','confidence_score','risk_score','coverage',
              'qualified','blockers','source_provenance_score','historical_reconstruction','scored_on')} | {
              'parts':[{k:p.get(k) for k in ('key','value','weight')} for p in a.get('parts',[])]}


def admit(state,signals,session,now):
    """Every new event, including unscored/rejected/research-only, is eligible for observation."""
    if state['last_session'] is not None and session<=state['last_session']:return []
    if now.tzinfo is None or str(now.astimezone(NY).date())!=session:raise ValueError('invalid actual decision time')
    records=[];known={r['event_id'] for r in state['pending']}
    for signal in signals:
        source=signal.get('source','unknown')
        event_id=signal.get('signal_id');symbol=signal.get('symbol')
        b=bucket(state,source);reason=None
        try:
            observed=datetime.fromisoformat(signal['observed_at'])
            if observed>now or not event_id or not symbol or event_id in known or signal.get('historical_only'):raise ValueError('invalid provenance')
            score=compact(signal)
            if score.get('historical_reconstruction'):raise ValueError('historical evidence')
            if score.get('scored_on') not in (None,session):raise ValueError('score date mismatch')
        except (KeyError,TypeError,ValueError):
            reason='invalid_excluded'
        if reason is None and len(state['pending'])>=MAX_PENDING:reason='capacity_excluded'
        # Preserve the complete decision-date denominator independently of
        # available outcomes. Missing data must not select a test cohort.
        assessment=signal.get('source_assessment') or {}
        cohort=None
        if source in ('USAspending','SEC Form 4') and assessment.get('version')==alpha.VERSION and not signal.get('historical_only') and not assessment.get('historical_reconstruction'):
            cohorts=state.setdefault('cohorts',{}).setdefault(source,{})
            cohort=cohorts.setdefault(session,{'decision_session':session,'expected':0,'resolved':0,'excluded':0,'expired':0,'entry_session':None,'exit_session':None})
            cohort['expected']+=1
            if reason:cohort['excluded']+=1
        if reason:
            state['counts'][reason]+=1;b[reason]+=1
            records.append({'event_id':event_id,'status':reason})
            continue
        row={'event_id':event_id,'symbol':symbol,'source':source,'decision_session':session,
             'recorded_at':now.isoformat(),'observed_at':signal['observed_at'],'assessment':score,
             'remaining':list(HORIZONS),'resolved_horizons':{},'last_attempt':None,'research_only':bool(signal.get('research_only')),
             'weight_predictions':signal.get('weight_predictions'),
             'prospective':True,'historical_only':False}
        state['pending'].append(row);known.add(event_id)
        state['counts']['admitted']+=1;b['admitted']+=1
        records.append({'event_id':event_id,'status':'admitted','decision_session':session})
    state['last_session']=session
    return records


def collect_bars(broker,symbols,start,now):
    data=broker.get('/v2/stocks/bars',data=True,params={'symbols':','.join(symbols),
        'timeframe':'1Day','start':str(start)+'T00:00:00Z','end':now.isoformat(),
        'adjustment':'all','feed':'iex','limit':10000,'sort':'asc'})
    if data.get('next_page_token'):raise ValueError('incomplete forward bars')
    out={}
    for symbol,rows in data.get('bars',{}).items():
        if symbol not in symbols:continue
        mapped={}
        for row in rows:
            d=row.get('t','')[:10]
            if d in mapped:raise ValueError('duplicate bar date')
            if d and positive(row.get('o')) and positive(row.get('c')):mapped[d]=row
        out[symbol]=mapped
    return out


def outcome(row,h,days,bars,now):
    future=[d for d in days if d>row['decision_session']]
    if len(future)<h:return None
    dates=future[:h];first,last=dates[0],dates[-1]
    s=bars.get(row['symbol'],{});spy=bars.get('SPY',{})
    if any(d not in s or d not in spy for d in dates):return None
    o,c=s[first]['o'],s[last]['c'];bo,bc=spy[first]['o'],spy[last]['c']
    if not all(positive(v) for v in (o,c,bo,bc)):return None
    earned=c*.999/(o*1.001)-1;passive=bc*.999/(bo*1.001)-1
    if not finite(earned-passive):return None
    return {'event_id':row['event_id'],'symbol':row['symbol'],'source':row['source'],
            'decision_session':row['decision_session'],'recorded_at':row['recorded_at'],
            'horizon':h,'entry_session':first,'exit_session':last,'resolved_at':now.isoformat(),
            'net_return':earned,'benchmark_return':passive,'excess_return':earned-passive,
            'assessment':row['assessment'],'weight_predictions':row.get('weight_predictions'),'prospective':True,'historical_only':False}


def resolve(state,broker,day,now):
    """Work oldest-attempted symbols first, retain pending failures and explicit expiry."""
    pending=state['pending'];resolved=[];expired=[];errors=[]
    # Excluded-only dates still need calendar maturity so a missing cohort
    # cannot silently disappear from a frozen test window.
    unresolved_dates=[d for by_date in state.get('cohorts',{}).values() for d,c in by_date.items() if c['exit_session'] is None]
    if not pending and not unresolved_dates:return {'resolved':resolved,'expired':expired,'errors':errors}
    candidates=[date.fromisoformat(r['decision_session']) for r in pending]+[date.fromisoformat(d) for d in unresolved_dates]
    start=max(day-timedelta(days=MAX_AGE_DAYS),min(candidates))
    # Calendar is authoritative, never infer weekdays or fill missing bars.
    try:
        cal=broker.get('/v2/calendar',params={'start':str(start),'end':str(day)})
        days=sorted({r['date'] for r in cal if str(start)<=r['date']<=str(day)})
        if not days or days[-1]!=str(day):raise ValueError('current exchange session missing')
    except Exception as exc:
        return {'resolved':resolved,'expired':expired,'errors':[type(exc).__name__]}
    cohorts=state.setdefault('cohorts',{})
    for source,by_date in cohorts.items():
        for d,c in by_date.items():
            if c['exit_session'] is not None:continue
            later=[s for s in days if s>d]
            if d>=str(start) and len(later)>=5:c.update(entry_session=later[0],exit_session=later[4])
            elif d<str(start):c['calendar_unresolved']=True
    due={}
    for r in pending:
        if r['decision_session']<str(start):continue
        future=sum(d>r['decision_session'] for d in days)
        if not r['remaining'] or future<min(r['remaining']):continue
        rank=(r.get('last_attempt') or '',r['decision_session'])
        s=r['symbol'];due[s]=min(due.get(s,rank),rank)
    selected=sorted(due,key=lambda s:(due[s],s))[:MAX_SYMBOLS]
    marks={}
    for i in range(0,len(selected),10):
        batch=sorted({'SPY',*selected[i:i+10]})
        try:marks.update(collect_bars(broker,batch,start,now))
        except Exception as exc:errors.append(type(exc).__name__)
    selected=set(selected);remaining=[]
    for row in pending:
        b=bucket(state,row['source'])
        cohort=cohorts.get(row['source'],{}).get(row['decision_session']) if row['assessment'].get('version')==alpha.VERSION else None
        if row['decision_session']<str(start):
            state['counts']['expired_events']+=1
            if cohort is not None and 5 in row['remaining']:cohort['expired']+=1
            for h in row['remaining']:
                b['horizons'][str(h)]['expired']+=1
                expired.append({'event_id':row['event_id'],'horizon':h,'reason':'unresolved_after_150_calendar_days'})
            continue
        if row['symbol'] not in selected:
            remaining.append(row);continue
        row['last_attempt']=str(day)
        left=[]
        for h in row['remaining']:
            r=outcome(row,h,days,marks,now)
            if r is None:left.append(h);continue
            resolved.append(r)
            row.setdefault('resolved_horizons',{})[str(h)]={k:r[k] for k in ('net_return','benchmark_return','excess_return')}
            tally=b['horizons'][str(h)];tally['resolved']+=1;tally['sum_excess']+=r['excess_return']
            if r['assessment'].get('qualified'):
                tally['qualified_resolved']+=1;tally['qualified_sum_excess']+=r['excess_return']
            if h==5 and r['assessment'].get('version')==alpha.VERSION:
                state['learning_rows'].append(r)
                if cohort is not None:cohort['resolved']+=1
        row['remaining']=left
        if left:remaining.append(row)
        elif set(row.get('resolved_horizons',{}))=={str(h) for h in HORIZONS}:
            # A common event cohort, not separately available samples at each
            # horizon. Descriptive only; no automatic exit tuning.
            matched=state.setdefault('matched_horizons',{}).setdefault(row['source'],{})
            for name in ('all','qualified') if row['assessment'].get('qualified') else ('all',):
                group=matched.setdefault(name,{'events':0,'horizons':{str(h):{'net_return':0.,'benchmark_return':0.,'excess_return':0.} for h in HORIZONS}})
                group['events']+=1
                for h,returns in row['resolved_horizons'].items():
                    for k,v in returns.items():group['horizons'][h][k]+=v
    state['pending']=remaining
    state['learning_rows']=state['learning_rows'][-MAX_LEARNING_ROWS:]
    state['last_resolution']={'session':str(day),'symbols_attempted':len(selected),'symbols_deferred':max(0,len(due)-len(selected)),
                              'resolved':len(resolved),'expired':len(expired),'errors':errors}
    return {'resolved':resolved,'expired':expired,'errors':errors}


def summary(state):
    sources={}
    for source,b in state['sources'].items():
        horizons={}
        for h,r in b['horizons'].items():
            pending=sum(str(x)==h for p in state['pending'] if p['source']==source for x in p['remaining'])
            horizons[h]={'resolved':r['resolved'],'pending':pending,'expired':r['expired'],
                'mean_excess_return':r['sum_excess']/r['resolved'] if r['resolved'] else None,
                'qualified_resolved':r['qualified_resolved'],
                'qualified_mean_excess_return':r['qualified_sum_excess']/r['qualified_resolved'] if r['qualified_resolved'] else None}
        sources[source]={k:b[k] for k in ('admitted','capacity_excluded','invalid_excluded')} | {'horizons':horizons}
    matched={s:{name:{'events':g['events'],'horizons':{h:{k:v/g['events'] for k,v in x.items()} for h,x in g['horizons'].items()}} for name,g in groups.items()} for s,groups in state.get('matched_horizons',{}).items()}
    return {'version':VERSION,'counts':state['counts'],'pending_events':len(state['pending']),
            'matched_holding_periods':matched,'holding_period_method':'Same fully resolved events across all 1/5/10/20/60-session horizons; descriptive event-weighted means, overlapping exposures, no optimal-horizon claim.',
            'learning_rows_retained':len(state['learning_rows']),'decision_cohorts':sum(len(v) for v in state.get('cohorts',{}).values()),'sources':sources,'last_resolution':state['last_resolution'],
            'method':'Actual recorded event decisions only; next session open to horizon close, adjusted IEX, 10 bp each side for both stock and SPY. Overlapping events are descriptive, not independent tests.',
            'research_only':True,'validated_alpha':False}

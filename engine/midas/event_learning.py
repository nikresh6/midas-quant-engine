"""Prospective, conservative weight learning for the simulated alternative fund.
All scored candidates (including passes) can enter the observation cohort.
A frozen challenger is evaluated only on subsequently observed events.
"""
from datetime import timedelta
from math import isfinite
from .event_scoring import WEIGHTS,BUY,MIN_COVERAGE,positive,VERSION

HORIZONS=(5,10,28)
MAX_PENDING=90

TRAIN_DAYS=15
TEST_DAYS=10
MIN_TRAIN=30
MIN_TEST=20

def initial():
    return {'weights':dict(WEIGHTS),'version':'baseline-v1','pending':[],
            'observations':[],'reviews':[],'challenger':None,'last_review_day':None}

def measured_score(parts,weights):
    known={p['key']:p['value'] for p in parts if p.get('value') is not None and p['key'] in weights}
    coverage=sum(weights[k] for k in known)
    if coverage<MIN_COVERAGE or not {'impact','freshness','source'}<=known.keys():return None
    return sum(known[k]*weights[k] for k in known)/coverage

def utility(rows,weights):
    # Equal event weights within each entry date; equal dates to reduce clustering.
    groups={};trades=0
    for r in rows:
        score=measured_score(r['parts'],weights) if r.get('eligible',True) else None
        buy=score is not None and round(score)>=BUY
        trades+=int(buy)
        # Cash has zero return; buy return net of simulated cost less SPY.
        groups.setdefault(r['entry_session'],[]).append(r['excess'] if buy else 0.)
    return (sum(sum(v)/len(v) for v in groups.values())/len(groups) if groups else 0.,trades)

def challenger_candidates(weights):
    for a in weights:
        for b in weights:
            if a==b or weights[a]+5>40 or weights[b]-5<5:continue
            w=dict(weights);w[a]+=5;w[b]-=5
            yield w

def independent_blocks(rows):
    # Nonoverlapping entry cohorts, with all same-day events grouped together.
    groups={}
    for row in rows:
        groups.setdefault(row['entry_session'],[]).append(row)
    selected=[];last_exit=''
    for entry,cohort in sorted(groups.items()):
        if entry<=last_exit:continue
        if any(not r.get('exit_session') for r in cohort):continue
        selected.extend(cohort)
        last_exit=max(r['exit_session'] for r in cohort)
    return selected

def evaluate(state,day):
    # Never blend old rubric labels with new scores or rewrite old outcomes.
    rows=independent_blocks([r for r in state['observations'] if r.get('rubric_version')==VERSION])
    challenger=state.get('challenger')
    if challenger and challenger.get('rubric_version')!=VERSION:
        state.setdefault('retired_challengers',[]).append(challenger)
        state['challenger']=None
        challenger=None
    if challenger:
        test=[r for r in rows if r['observed_session']>challenger['frozen_on']]
        days=len({r['entry_session'] for r in test})
        if len(test)<MIN_TEST or days<TEST_DAYS:return
        old,nold=utility(test,challenger['baseline']);new,nnew=utility(test,challenger['weights'])
        accepted=nold>=5 and nnew>=5 and new>0 and new-old>=.002
        review={'date':day,'accepted':accepted,'baseline_excess':old,'challenger_excess':new,
                'events':len(test),'sessions':days,'old_weights':challenger['baseline'],
                'new_weights':challenger['weights'],'baseline_trades':nold,'challenger_trades':nnew,
                'frozen_on':challenger['frozen_on']}
        state['reviews']=(state['reviews']+[review])[-30:]
        if accepted:
            state['weights']=dict(challenger['weights']);state['version']='learned-'+day
        state['challenger']=None;state['last_review_day']=day
        return
    if state.get('last_review_day')==day:return
    # Fit on mature outcomes only, then freeze before collecting new events.
    train=rows[-300:]
    if len(train)<MIN_TRAIN or len({r['entry_session'] for r in train})<TRAIN_DAYS:return
    old,nold=utility(train,state['weights'])
    if nold<5:return
    candidates=[]
    for weights in challenger_candidates(state['weights']):
        value,n=utility(train,weights)
        if n>=5 and value-old>=.001:candidates.append((value,weights))
    if not candidates:return
    value,weights=max(candidates,key=lambda x:x[0])
    state['challenger']={'frozen_on':day,'weights':weights,'baseline':dict(state['weights']),
                          'rubric_version':VERSION,'training_events':len(train),'training_excess':value,'baseline_training_excess':old}

def track(state,events,session):
    pending=state['pending']
    occupied={x['symbol'] for x in pending}
    # One unresolved observation per ticker, not multiple correlated reports.
    for event in sorted(events,key=lambda e:e['id']):
        if event['symbol'] in occupied or not event.get('assessment') or len(pending)>=MAX_PENDING:continue
        pending.append({'id':event['id'],'symbol':event['symbol'],'observed_session':session,
                        'parts':event['assessment']['parts'],'eligible':event['assessment'].get('eligible',True),
                        'rubric_version':event['assessment'].get('version'),'decision_score':event['assessment'].get('score'),'outcomes':{}})
        occupied.add(event['symbol'])

def resolve(state,broker,day,now):
    pending=state['pending']
    if not pending:return
    oldest=min(x['observed_session'] for x in pending)
    # Bounded window; no invented observations when data is missing.
    start=max(day-timedelta(days=90),type(day).fromisoformat(oldest))
    symbols=sorted({'SPY'}|{x['symbol'] for x in pending})
    cal=broker.get('/v2/calendar',params={'start':str(start),'end':str(day)})
    sessions=sorted({x['date'] for x in cal})
    bars={}
    for offset in range(0,len(symbols),20):
        result=broker.get('/v2/stocks/bars',data=True,params={'symbols':','.join(symbols[offset:offset+20]),
            'timeframe':'1Day','start':str(start)+'T00:00:00Z','end':now.isoformat(),
            'adjustment':'all','feed':'iex','limit':10000,'sort':'asc'})
        if result.get('next_page_token'):return
        bars.update({s:{b['t'][:10]:b for b in seq if b.get('t')} for s,seq in result.get('bars',{}).items()})
    remaining=[]
    for x in pending:
        if x['observed_session']<str(start):
            state['expired_pending']=state.get('expired_pending',0)+1
            continue
        future=[s for s in sessions if s>x['observed_session']]
        outcomes=x.setdefault('outcomes',{})
        for horizon in HORIZONS:
            key=str(horizon)
            if key in outcomes or len(future)<horizon:continue
            entry,exit=future[0],future[horizon-1]
            try:
                a=bars[x['symbol']][entry]['o'];b=bars[x['symbol']][exit]['c']
                c=bars['SPY'][entry]['o'];d=bars['SPY'][exit]['c']
                if not all(positive(v) for v in (a,b,c,d)):raise ValueError('invalid marks')
            except (KeyError,TypeError,ValueError):continue
            ret=b*.999/(a*1.001)-1;benchmark=d/c-1
            if not isfinite(ret-benchmark):continue
            outcomes[key]={'entry_session':entry,'exit_session':exit,'return':ret,'benchmark_return':benchmark,'excess':ret-benchmark}
            if horizon==5 and not any(r['id']==x['id'] for r in state['observations']):
                state['observations'].append({**x,**outcomes[key],'outcomes':dict(outcomes)})
        for row in state['observations']:
            if row['id']==x['id']:row['outcomes']=dict(outcomes)
        if len(outcomes)<len(HORIZONS):remaining.append(x)
    state['pending']=remaining
    # Keep frozen challenger test evidence even if the ordinary rolling window is full.
    state['observations']=state['observations'][-1000:]

def summary(state):
    challenger=state.get('challenger')
    all_rows=state['observations']
    rows=independent_blocks([r for r in all_rows if r.get('rubric_version')==VERSION])
    test=[r for r in rows if challenger and r['observed_session']>challenger['frozen_on']]
    horizons={}
    for h in HORIZONS:
        values=[r.get('outcomes',{}).get(str(h)) for r in all_rows if r.get('rubric_version')==VERSION]
        values=[v for v in values if v is not None]
        horizons[str(h)]={'count':len(values),'mean_excess':sum(v['excess'] for v in values)/len(values) if values else None}
    bins={}
    for low,high in [(0,54),(55,74),(75,100)]:
        group=[r for r in all_rows if r.get('rubric_version')==VERSION and (score:=r.get('decision_score')) is not None and low<=round(score)<=high]
        bins[f'{low}-{high}']={'count':len(group),'mean_excess':sum(r['excess'] for r in group)/len(group) if group else None}
    return {'weights':state['weights'],'version':state['version'],'resolved':len(rows),
            'pending':len(state['pending']),'all_resolved':len(all_rows),'expired_pending':state.get('expired_pending',0),'horizons':horizons,'score_bins':bins,'training_minimum':MIN_TRAIN,'training_days':TRAIN_DAYS,
            'validation_minimum':MIN_TEST,'validation_days':TEST_DAYS,
            'resolved_days':len({r['entry_session'] for r in rows}),'challenger':challenger,
            'test_events':len(test),'test_days':len({r['entry_session'] for r in test}),
            'reviews':state['reviews'][-10:],'method':'Five-session training objective versus SPY net of costs; nonoverlapping entry cohorts, current rubric only. 10- and 28-session labels are diagnostics. Weights change only after frozen prospective validation.'}

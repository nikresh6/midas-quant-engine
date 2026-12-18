"""Prospective, conservative weight learning for the simulated alternative fund.
All scored candidates (including passes) can enter the observation cohort.
A frozen challenger is evaluated only on subsequently observed events.
"""
from datetime import timedelta
from math import isfinite
from .event_scoring import WEIGHTS,BUY,MIN_COVERAGE,positive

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
        score=measured_score(r['parts'],weights)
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

def evaluate(state,day):
    rows=state['observations']
    challenger=state.get('challenger')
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
                          'training_events':len(train),'training_excess':value,'baseline_training_excess':old}

def track(state,events,session):
    pending=state['pending']
    occupied={x['symbol'] for x in pending}
    # One unresolved observation per ticker, not multiple correlated reports.
    for event in sorted(events,key=lambda e:e['id']):
        if event['symbol'] in occupied or not event.get('assessment'):continue
        pending.append({'id':event['id'],'symbol':event['symbol'],'observed_session':session,
                        'parts':event['assessment']['parts']})
        occupied.add(event['symbol'])

# Keep each request small and bound work per close; one incomplete symbol
# batch must never prevent independent cohorts from resolving.
BAR_BATCH_SIZE=20
MAX_BAR_BATCHES=10
MAX_BAR_PAGES=4

def _batch_bars(broker,symbols,start,now):
    params={'symbols':','.join(sorted({'SPY'}|set(symbols))),
        'timeframe':'1Day','start':str(start)+'T00:00:00Z','end':now.isoformat(),
        'adjustment':'all','feed':'iex','limit':10000,'sort':'asc'}
    bars={};tokens=set()
    for _ in range(MAX_BAR_PAGES):
        result=broker.get('/v2/stocks/bars',data=True,params=dict(params))
        for symbol,seq in result.get('bars',{}).items():
            bars.setdefault(symbol,{}).update({b['t'][:10]:b for b in seq if b.get('t')})
        token=result.get('next_page_token')
        if not token:return bars
        if token in tokens:break
        tokens.add(token);params['page_token']=token
    # A truncated batch is not evidence of missing prices.
    return None

def resolve(state,broker,day,now):
    pending=state['pending']
    if not pending:return
    cutoff=day-timedelta(days=45)
    expired=[x for x in pending if x['observed_session']<str(cutoff)]
    active=[x for x in pending if x['observed_session']>=str(cutoff)]
    if not active:
        state['expired_unresolved']=state.get('expired_unresolved',0)+len(expired)
        state['pending']=[]
        return
    start=type(day).fromisoformat(min(x['observed_session'] for x in active))
    cal=broker.get('/v2/calendar',params={'start':str(start),'end':str(day)})
    sessions=sorted({x['date'] for x in cal if str(start)<=x['date']<=str(day)})
    mature={}
    for x in sorted(active,key=lambda x:(x['observed_session'],x['id'])):
        future=[s for s in sessions if s>x['observed_session']]
        if len(future)>=5:mature[x['id']]=(x,future[0],future[4])
    symbols=list(dict.fromkeys(x['symbol'] for x,_,_ in mature.values()))
    resolved=set();batch_failures=0
    # Rotate deferred batches between runs to avoid starvation when the queue
    # exceeds the fixed request budget or a symbol persistently lacks bars.
    cursor=state.get('bar_batch_cursor',0)%max(1,len(symbols))
    symbols=symbols[cursor:]+symbols[:cursor]
    selected=symbols[:BAR_BATCH_SIZE*MAX_BAR_BATCHES]
    for offset in range(0,len(selected),BAR_BATCH_SIZE):
        batch=selected[offset:offset+BAR_BATCH_SIZE]
        batch_symbols=set(batch)
        try:
            bars=_batch_bars(broker,batch,start,now)
        except Exception:
            batch_failures+=1;continue
        if bars is None:
            batch_failures+=1;continue
        for x,entry,exit in mature.values():
            if x['symbol'] not in batch_symbols:continue
            try:
                a=bars[x['symbol']][entry]['o'];b=bars[x['symbol']][exit]['c']
                c=bars['SPY'][entry]['o'];d=bars['SPY'][exit]['c']
                if not all(positive(v) for v in (a,b,c,d)):raise ValueError('invalid marks')
                ret=b*.999/(a*1.001)-1;benchmark=d/c-1
                if not isfinite(ret-benchmark):continue
            except (KeyError,TypeError,ValueError,OverflowError):continue
            state['observations'].append({**x,'entry_session':entry,'exit_session':exit,
                'return':ret,'benchmark_return':benchmark,'excess':ret-benchmark})
            resolved.add(x['id'])
    state['bar_batch_cursor']=(cursor+len(selected))%max(1,len(symbols))
    state['last_resolution']={'session':str(day),'mature':len(mature),'resolved':len(resolved),
                              'failed_batches':batch_failures,'deferred_symbols':len(symbols)-len(selected)}
    state['expired_unresolved']=state.get('expired_unresolved',0)+len(expired)
    state['pending']=[x for x in active if x['id'] not in resolved]
    state['observations']=state['observations'][-1000:]

def summary(state):
    challenger=state.get('challenger')
    rows=state['observations']
    test=[r for r in rows if challenger and r['observed_session']>challenger['frozen_on']]
    return {'weights':state['weights'],'version':state['version'],'resolved':len(rows),
            'pending':len(state['pending']),'expired_unresolved':state.get('expired_unresolved',0),
            'last_resolution':state.get('last_resolution'),'training_minimum':MIN_TRAIN,'training_days':TRAIN_DAYS,
            'validation_minimum':MIN_TEST,'validation_days':TEST_DAYS,
            'resolved_days':len({r['entry_session'] for r in rows}),'challenger':challenger,
            'test_events':len(test),'test_days':len({r['entry_session'] for r in test}),
            'reviews':state['reviews'][-10:],'method':'Five-session return versus SPY, with simulated costs. Weights change only after a frozen challenger passes a later test.'}

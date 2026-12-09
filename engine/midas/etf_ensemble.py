"""Frozen ETF challengers: training-only clustering, fixed votes and forward journals.

No broker order interfaces. Historical adjusted-close results are diagnostic;
actual simulation fills are independently recorded by the research ledger.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
from zoneinfo import ZoneInfo
import numpy as np
from .core import Strategy, signal, metrics
from .learning import entry_indices
from .evidence import data_fingerprint

VERSION='etf-ensemble-v1'
ET=ZoneInfo('America/New_York')
SYMBOLS=('SPY','QQQ','IWM','TLT','GLD')
POLICIES=('majority','regime')
MAX_MEMBERS=5
MIN_MEMBERS=2
BOOTSTRAPS=399
BLOCK=10
CORRELATION=.85
COST=.001
STRESS_COST=.0032


def key(s):
    return f'{s.family}:{s.fast}:{s.slow}'


def spec(s):
    return {'name':s.name,'family':s.family,'fast':s.fast,'slow':s.slow}


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def data_arrays(bars):
    dates=[b['t'] for b in bars]
    days=[d[:10] for d in dates]
    p=np.array([float(b['c']) for b in bars])
    if len(p)<400 or days!=sorted(set(days)) or not np.isfinite(p).all() or (p<=0).any():
        raise ValueError('invalid ensemble completed history')
    return dates,p


def positions(s,p):
    v=np.asarray(signal(s,p),dtype=float)
    if v.shape!=p.shape or not np.isin(v,[0.,1.]).all():
        raise ValueError('nonbinary ensemble constituent')
    return v


def held(v):
    # Decision at t; historical proxy enters close t+1, earns t+1 to t+2.
    return np.r_[0.,v[:-2]]


def net(v,p,cost=COST,extra_delay=False):
    h=held(v)
    if extra_delay:h=np.r_[0.,h[:-1]]
    return h*(p[1:]/p[:-1]-1)-np.abs(np.diff(np.r_[0.,h]))*cost


def regimes(p):
    out=np.full(len(p),'unknown',dtype=object)
    for t in range(199,len(p)):
        r=p[t-19:t+1]/p[t-20:t]-1
        vol=float(np.std(r,ddof=1)*np.sqrt(252))
        out[t]='elevated_volatility' if vol>.25 else 'uptrend' if p[t]>np.mean(p[t-199:t+1]) else 'defensive_trend'
    return out


def votes(matrix,states,policy):
    if len(matrix)<MIN_MEMBERS:raise ValueError('insufficient diverse constituents')
    count=np.sum(matrix,axis=0)
    required=np.full(len(states),len(matrix)//2+1)
    if policy=='regime':
        required[states=='elevated_volatility']=max(len(matrix)//2+1,int(np.ceil(2*len(matrix)/3)))
    return (count>=required).astype(float)


def correlation(x,y):
    if np.std(x)<1e-12 or np.std(y)<1e-12:
        return 1. if np.array_equal(x,y) else 0.
    return float(np.clip(np.corrcoef(x,y)[0,1],-1,1))


def rank_candidates(p,strategies,matrix,retired=()):
    raw=p[1:]/p[:-1]-1
    n=len(raw);a,b=int(n*.60),int(n*.80)
    if min(b-a,n-b)<30:raise ValueError('insufficient validation folds')
    rows=[];excess=[];returns=[]
    for s,v in zip(strategies,matrix):
        base=net(v,p);exp=held(v);entries=entry_indices(exp)
        stresses=[base,net(v,p,STRESS_COST),net(v,p,COST,True)]
        alpha=[[float(np.mean(x[lo:hi]-raw[lo:hi])*252) for lo,hi in ((a,b),(b,n))] for x in stresses]
        fold_entries=[int(np.count_nonzero((entries>=lo)&(entries<hi))) for lo,hi in ((a,b),(b,n))]
        informative=len(entries)>=3 and min(fold_entries)>=1 and np.count_nonzero(exp[a:])>=10
        score=min(min(x) for x in alpha)
        reason=('retired' if key(s) in retired else 'insufficient_activity' if not informative else
                'nonpositive_stressed_excess' if score<=0 else 'eligible')
        rows.append({'key':key(s),'family':s.family,'spec':spec(s),'training_entries':int(len(entries)),
                     'validation_entries':fold_entries,'active_validation_sessions':int(np.count_nonzero(exp[a:])),
                     'annualized_arithmetic_excess_by_scenario':dict(zip(('base_10bps','cost_32bps','extra_bar_delay'),alpha)),
                     'rank_score':score,'status':reason})
        excess.append(base[a:]-raw[a:])
        returns.append(base[a:])
    return rows,np.asarray(excess),np.asarray(returns),a


def max_stat_pvalues(excess,n=BOOTSTRAPS,seed=20261208):
    """One-sided centered moving-block max-t approximation.

    Joint resampling retains candidate dependence and local serial dependence.
    Includes all evaluated variants, not only the selected winners. Bonferroni
    across the fixed five ETFs. These are conditional exploratory diagnostics,
    not independent program-level or ensemble significance tests.
    """
    x=np.asarray(excess,dtype=float)
    if x.ndim!=2 or not len(x) or x.shape[1]<40 or not np.isfinite(x).all():
        raise ValueError('invalid multiple-testing matrix')
    size=x.shape[1]
    scale=np.std(x,axis=1,ddof=1)
    usable=scale>1e-12
    safe=np.where(usable,scale,1.)
    observed=np.mean(x,axis=1)/safe*np.sqrt(size)
    centered=(x-np.mean(x,axis=1,keepdims=True))/safe[:,None]
    centered[~usable]=0.
    rng=np.random.default_rng(seed); maxima=[]
    blocks=int(np.ceil(size/BLOCK))
    for i in range(0,n,16):
        count=min(16,n-i)
        starts=rng.integers(0,size-BLOCK+1,size=(count,blocks))
        idx=(starts[:,:,None]+np.arange(BLOCK)).reshape(count,-1)[:,:size]
        counts=np.array([np.bincount(r,minlength=size) for r in idx],dtype=float)
        maxima.extend(np.max(centered@counts.T/np.sqrt(size),axis=0))
    maxima=np.asarray(maxima)
    return [min(1.,len(SYMBOLS)*(1+int(np.count_nonzero(maxima>=t)))/(n+1)) if ok else None
            for t,ok in zip(observed,usable)]


def clusters(rows,matrix,returns,a):
    """Greedy ranked representatives; same family or correlated signals collapse."""
    eligible=sorted((i for i,r in enumerate(rows) if r['status']=='eligible'),
                    key=lambda i:(-rows[i]['rank_score'],rows[i]['key']))
    groups=[];pairs=[]
    for i in eligible:
        matched=False
        for g in groups:
            j=g['representative_index']
            c=correlation(held(matrix[i])[a:],held(matrix[j])[a:])
            r=correlation(returns[i],returns[j])
            same=rows[i]['family']==rows[j]['family']
            pairs.append({'a':rows[i]['key'],'b':rows[j]['key'],'signal_correlation':c,'return_correlation':r,'same_family':same})
            if same or abs(c)>=CORRELATION or abs(r)>=CORRELATION:
                g['members'].append(rows[i]['key'])
                rows[i]['cluster_representative']=rows[j]['key']
                matched=True;break
        if not matched:
            groups.append({'representative_index':i,'representative':rows[i]['key'],'members':[rows[i]['key']]})
            rows[i]['cluster_representative']=rows[i]['key']
    return groups,pairs


def choose(p,strategies,matrix,retired=(),with_pvalues=False):
    rows,excess,returns,a=rank_candidates(p,strategies,matrix,retired)
    if with_pvalues:
        for r,pv in zip(rows,max_stat_pvalues(excess)):
            r['adjusted_training_pvalue']=pv
    groups,pairs=clusters(rows,matrix,returns,a)
    # Greedy clusters need not imply every member within a cluster correlates
    # with every other member. Representatives are pairwise screened.
    selected=[g['representative_index'] for g in groups[:MAX_MEMBERS]]
    return selected,rows,groups,pairs


def window_report(p,v,lo,hi):
    if hi-lo<30:return None
    earned=net(v,p)[lo:hi]
    passive=(p[1:]/p[:-1]-1)[lo:hi].copy();passive[0]-=COST
    return {'net':metrics(earned),'passive':metrics(passive),
            'excess_total_return':float(np.prod(1+earned)-np.prod(1+passive)),
            'cost_32bps':metrics(net(v,p,STRESS_COST)[lo:hi]),
            'extra_bar_delay':metrics(net(v,p,COST,True)[lo:hi]),
            'entries':int(np.count_nonzero((entry_indices(held(v))>=lo)&(entry_indices(held(v))<hi))),
            'active_sessions':int(np.count_nonzero(held(v)[lo:hi]))}


def nested_walk_forward(p,strategies,matrix,retired):
    """Re-select using only information before each chronological test fold."""
    n=len(p);reports=[]
    for fraction,next_fraction in ((.60,.80),(.80,1.)):
        cutoff=int(n*fraction);end=int(n*next_fraction)
        if cutoff<400 or end-cutoff<30:
            reports.append({'status':'insufficient_history','fit_prices':cutoff});continue
        idx,*_=choose(p[:cutoff],strategies,matrix[:,:cutoff],retired)
        row={'fit_prices':cutoff,'test_first_return_index':cutoff-1,'test_last_return_index':end-2,
             'members':[key(strategies[i]) for i in idx],'status':'evaluated' if len(idx)>=MIN_MEMBERS else 'no_diverse_selection'}
        # No retrospectively constructed allocation if fewer than two qualify.
        if len(idx)>=MIN_MEMBERS:
            states=regimes(p[:end])
            row['policies']={policy:window_report(p[:end],votes(matrix[idx,:end],states,policy),cutoff-1,end-1)
                             for policy in POLICIES}
        reports.append(row)
    return reports


def fit(symbol,bars,training_count,candidates,retired,provider,frozen_at):
    dates,p=data_arrays(bars)
    if symbol not in SYMBOLS or type(training_count) is not int or not 400<=training_count<=int(len(p)*.55):
        raise ValueError('invalid frozen ensemble training boundary')
    train=p[:training_count]
    # Candidate histories are calculated on the prefix only, once at fit.
    strategies=[];matrix=[];unavailable=[]
    for s in candidates:
        try:
            if len(train)<s.slow+80:raise ValueError('insufficient warmup')
            matrix.append(positions(s,train));strategies.append(s)
        except (ValueError,TypeError,IndexError) as exc:
            unavailable.append({'key':key(s),'reason':type(exc).__name__})
    if not strategies:raise ValueError('no evaluable ensemble constituents')
    matrix=np.asarray(matrix)
    idx,rows,groups,pairs=choose(train,strategies,matrix,retired,True)
    members=[spec(strategies[i]) for i in idx]
    artifact={'version':VERSION,'symbol':symbol,'provider':provider,
              'frozen_at':frozen_at.isoformat(),'training_count':training_count,
              'training_dates':dates[:training_count],
              'normalized_training_prices':(train/train[0]).tolist(),
              'training_price_fingerprint':data_fingerprint(bars[:training_count]),
              'member_signal_hashes':[digest(matrix[i].tolist()) for i in idx],
              'members':members,'candidates':rows,'unavailable_candidates':unavailable,
              'registry_count':len(candidates),'retired_at_freeze':list(retired),
              'clusters':[{k:v for k,v in g.items() if k!='representative_index'} for g in groups],
              'correlation_checks':pairs,'walk_forward':nested_walk_forward(train,strategies,matrix,retired),
              'multiple_testing':{'method':'centered joint moving-block max-t; Bonferroni across five ETFs',
                 'resamples':BOOTSTRAPS,'block':BLOCK,'candidate_count':len(rows),
                 'conditional_training_diagnostic':True,'ensemble_pvalue':None},
              'status':'frozen' if len(idx)>=MIN_MEMBERS else 'insufficient_diverse_candidates',
              'selection_scope':'training prefix only; registry and historical period previously researched',
              'research_only':True,'paper_qualified':False}
    artifact['model_id']=VERSION+'-'+digest(artifact)[:24]
    return artifact


def report(model,bars,provider):
    dates,p=data_arrays(bars);count=model['training_count']
    if provider!=model['provider'] or dates[:count]!=model['training_dates'] or not np.allclose(
            p[:count]/p[0],model['normalized_training_prices'],rtol=2e-6,atol=1e-10):
        raise ValueError('frozen ensemble training vintage changed')
    result={'version':VERSION,'model_id':model['model_id'],'symbol':model['symbol'],'asof':dates[-1][:10],
            'status':model['status'],'members':model['members'],'cluster_count':len(model['clusters']),
            'registry_count':model['registry_count'],'training_end':dates[count-1][:10],
            'holdout_scope':'previously researched chronological holdout; not independent program-level evidence',
            'research_only':True,'paper_qualified':False,'historical':{},'signals':{}}
    if len(model['members'])<MIN_MEMBERS:return result
    matrix=np.asarray([positions(Strategy(**s),p) for s in model['members']])
    if [digest(v[:count].tolist()) for v in matrix]!=model['member_signal_hashes']:
        raise ValueError('frozen ensemble member signal history changed')
    states=regimes(p)
    result['regime']=str(states[-1])
    result['votes']=[{'key':key(Strategy(**s)),'signal':float(v[-1])} for s,v in zip(model['members'],matrix)]
    raw=p[1:]/p[:-1]-1
    for policy in POLICIES:
        v=votes(matrix,states,policy)
        result['signals'][policy]=float(v[-1])
        net_returns=net(v,p);by_regime={}
        # Decision t applies to return t+1. Align masks with that delay.
        labels=np.concatenate((['unknown'],states[:-2]))
        for label in ('uptrend','defensive_trend','elevated_volatility'):
            use=(labels==label)&(np.arange(len(raw))>=count-1)
            n=int(np.count_nonzero(use))
            by_regime[label]={'sessions':n,'active_sessions':int(np.count_nonzero(held(v)[use])),
                              'mean_net_return':float(np.mean(net_returns[use])) if n>=30 else None,
                              'mean_excess_return':float(np.mean(net_returns[use]-raw[use])) if n>=30 else None}
        result['historical'][policy]={'holdout':window_report(p,v,count-1,len(p)-1),
                                      'regimes':by_regime}
    return result


def model_key(symbol):return 'ensemble:model:v1:'+symbol
def latest_key(symbol):return 'ensemble:latest:v1:'+symbol
def decision_key(symbol,session):return 'ensemble:decision:v1:'+symbol+':'+session


def timely(now,session):
    if now.tzinfo is None or now.utcoffset() is None:return False
    local=now.astimezone(ET)
    return local.date().isoformat()==session and local.weekday()<5 and (local.hour,local.minute)>=(16,45)


def resolve_forward(store,model,bars,calendar,now):
    """Resolve only actually saved decisions against verified next two sessions.

    This conservative adjusted-close proxy is separate from raw-price fills.
    Missing calendar or marks remain unresolved, never a zero return.
    """
    symbol=model['symbol'];mid=model['model_id']
    prefix='ensemble:decision:v1:'+symbol+':'
    outcome_prefix='ensemble:outcome:v1:'+symbol+':'
    decisions=store.state_prefix(prefix,limit=1000)
    outcomes=store.state_prefix(outcome_prefix,limit=1000)
    known={r['session'] for r in outcomes if r.get('model_id')==mid}
    lookup={b['t'][:10]:float(b['c']) for b in bars}
    days=sorted({r['date'] for r in (calendar or [])})
    new=0
    for d in decisions:
        day=d.get('session')
        if d.get('model_id')!=mid or day in known or day not in days:continue
        i=days.index(day)
        if i+2>=len(days):continue
        entry,exit=days[i+1:i+3]
        if entry not in lookup or exit not in lookup:continue
        try:
            observed=datetime.fromisoformat(d['observed_at'])
            signals=d['signals']
            if (not timely(observed,day) or observed>now or set(signals)!=set(POLICIES)
                or any(type(v) not in (int,float) or v not in (0.,1.) for v in signals.values())):continue
        except (KeyError,ValueError,TypeError):continue
        raw=lookup[exit]/lookup[entry]-1
        if not np.isfinite(raw) or raw<=-1:continue
        outcome={'model_id':mid,'symbol':symbol,'session':day,'entry_session':entry,'exit_session':exit,
                 'resolved_at':now.isoformat(),'provider':model['provider'],'signals':signals,
                 'benchmark_return':raw,'returns':{k:float(v*(raw-2*COST)) for k,v in signals.items()}}
        if any(r<=-1 for r in outcome['returns'].values()):continue
        if store.state_once(outcome_prefix+day,outcome):new+=1
    if new:outcomes=store.state_prefix(outcome_prefix,limit=1000)
    rows=sorted((r for r in outcomes if r.get('model_id')==mid),key=lambda r:r['session'])
    n=len(rows)
    summary={'sessions':n,'pending_or_unresolved':max(0,len([d for d in decisions if d.get('model_id')==mid])-n),
             'calendar_status':'verified_recent_sessions' if days else 'unavailable',
             'window_limit':1000,'first_decision':rows[0]['session'] if rows else None,
             'last_decision':rows[-1]['session'] if rows else None,
             'method':'One-bar delayed adjusted-close proxy; 20 bps per active observation; not portfolio fills.',
             'independent_program_level_holdout':False,'prospective_only':True,'paper_qualified':False,'policies':{}}
    passive=np.array([r['benchmark_return'] for r in rows])
    for policy in POLICIES:
        earned=np.array([r['returns'][policy] for r in rows])
        total=float(np.prod(1+earned)-1) if n else None
        benchmark=float(np.prod(1+passive)-1) if n else None
        summary['policies'][policy]={'return':total,'benchmark_return':benchmark,
            'excess_return':total-benchmark if n else None,
            'active_sessions':sum(r['signals'][policy]==1 for r in rows),
            'metrics':metrics(earned) if n>=30 else None,
            'benchmark_metrics':metrics(passive) if n>=30 else None}
    return summary


def run_symbol(store,symbol,bars,training_count,candidates,retired,provider,now,record_forward,calendar=None,clock=None):
    """Freeze once; on later dates compute only selected constituent signals."""
    session=bars[-1]['t'][:10]
    admissible=record_forward and timely(now,session)
    model=store.get_state(model_key(symbol))
    if model is None:
        if not admissible:return {'status':'awaiting_live_freeze','symbol':symbol}
        candidate=fit(symbol,bars,training_count,candidates,retired,provider,now)
        store.state_once(model_key(symbol),candidate)
        model=store.get_state(model_key(symbol))
    # Historical reports may refresh; only an admitted actual close can create a decision.
    fingerprint=data_fingerprint(bars)
    previous=store.get_state(latest_key(symbol)) or {}
    if previous.get('data_fingerprint')==fingerprint and previous.get('model_id')==model['model_id'] and previous.get('provider')==provider and previous.get('status')!='blocked':
        result={k:v for k,v in previous.items() if k not in ('forward_decision_saved','checked_at')}
    else:
        result=report(model,bars,provider)
        result.update(data_fingerprint=fingerprint,provider=provider)
    # Fit and report computation may be slow; never timestamp a newly saved
    # decision before it actually exists. Tests supply a deterministic clock.
    observed_at=clock() if clock else now
    admissible=admissible and timely(observed_at,session)
    result['checked_at']=observed_at.isoformat()
    if admissible and set(result['signals'])==set(POLICIES):
        decision={'version':VERSION,'model_id':model['model_id'],'symbol':symbol,'session':session,
                  'observed_at':observed_at.isoformat(),'signals':result['signals'],'votes':result['votes'],
                  'regime':result['regime'],'data_fingerprint':fingerprint,'research_only':True}
        store.state_once(decision_key(symbol,session),decision)
        saved=store.get_state(decision_key(symbol,session))
        if saved.get('model_id')!=model['model_id'] or saved.get('signals')!=decision['signals']:
            raise ValueError('immutable ensemble decision disagrees with current evaluation')
        result['forward_decision_saved']=True
    else:
        result['forward_decision_saved']=bool(store.get_state(decision_key(symbol,session)))
    result['forward']=resolve_forward(store,model,bars,calendar,observed_at)
    store.set_state(latest_key(symbol),result)
    return result


def read_decision(store,symbol,session,now):
    """Only the original current-session observation can create a shadow intent."""
    row=store.get_state(decision_key(symbol,session))
    model=store.get_state(model_key(symbol))
    latest=store.get_state(latest_key(symbol)) or {}
    if not row or not model or latest.get('status')=='blocked':return None
    try:
        observed=datetime.fromisoformat(row['observed_at'])
        signals=row['signals']
        if (row['model_id']!=model['model_id'] or row['symbol']!=symbol or row['session']!=session
            or row['version']!=VERSION or row.get('research_only') is not True or observed>now
            or not timely(observed,session) or set(signals)!=set(POLICIES)
            or any(type(v) not in (float,int) or v not in (0.,1.) for v in signals.values())):return None
    except (KeyError,ValueError,TypeError):return None
    return row

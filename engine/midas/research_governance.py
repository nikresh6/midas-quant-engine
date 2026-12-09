"""Frozen, prospective research promotion and source weight challengers.

Research promotion is a lifecycle label only. This module never changes
primary allocations, v1/v2 frozen shadow rules, broker flags or order policy.
"""
from datetime import date,datetime
from hashlib import sha256
from math import isfinite
from statistics import mean
import json
import numpy as np
from . import simulation as sim, alternative_alpha as alpha
from .core import metrics

VERSION='research-governance-v1'
WINDOW=60
MIN_BUYS=5
MIN_ACTIVE_DAYS=5
MAX_DRAWDOWN=.20
MAX_EXCESS_FAMILY=len(sim.SHADOWS['alternative'])+len(sim.SHADOWS['quant'])
BOOTSTRAPS=1999
BLOCK=10
TRAIN_GROUPS=12
TEST_GROUPS=12
MIN_EVENTS=30
SOURCES=('USAspending','SEC Form 4')


def finite(v):return type(v) in (int,float) and isfinite(v)
def digest(value):return sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()[:24]


def cutoff(round_number,family_count):
    # Summable alpha allocation across sequential reviews, Bonferroni across
    # fixed strategies/sources. Conservative, conditional bootstrap diagnostic.
    return .05/(family_count*round_number*(round_number+1))


def centered_pvalue(values,block=BLOCK):
    x=np.array(values,dtype=float);n=len(x)
    if n<block or not np.isfinite(x).all():return None
    if np.std(x)<1e-12:return None
    observed=float(np.mean(x));center=x-observed
    rng=np.random.default_rng(20261208)
    k=int(np.ceil(n/block));hits=0
    for i in range(0,BOOTSTRAPS,32):
        size=min(32,BOOTSTRAPS-i)
        starts=rng.integers(0,n,size=(size,k))
        idx=(starts[:,:,None]+np.arange(block)).reshape(size,-1)[:,:n]%n
        hits+=int(np.count_nonzero(np.mean(center[idx],axis=1)>=observed))
    return (hits+1)/(BOOTSTRAPS+1)


def frozen_policy(strategy_id,store=None):
    policy={'registry':sim.REGISTRY[strategy_id],'strategy_id':strategy_id,
            'window':WINDOW,'max_drawdown':MAX_DRAWDOWN,'min_buys':MIN_BUYS,
            'min_active_days':MIN_ACTIVE_DAYS,'cost':sim.COST,'version':VERSION}
    from . import portfolio_risk as risk
    if strategy_id in alpha.SHADOWS or strategy_id==risk.ALT:policy['source_model']=alpha.policy_summary()
    policy['accounting_guard_version']=risk.VERSION
    if strategy_id in risk.RULES:policy['portfolio_risk']=risk.policy(strategy_id)
    if strategy_id.startswith('etf-ensemble-'):
        from .etf_ensemble import model_key
        models={s:(store.get_state(model_key(s)) or {}) for s in sim.ETFS} if store else {}
        # Freeze all five assets, including a documented insufficient-diversity
        # result. A later membership change starts a new review cohort.
        if len(models)!=len(sim.ETFS) or any(not m.get('model_id') for m in models.values()):return None
        policy['constituent_model_ids']={s:m['model_id'] for s,m in models.items()}
    return policy


def initial():
    return {'version':VERSION,'strategies':{},'weight_models':{},'reviews':[]}


def history(fund):
    return {r['session']:r for r in fund.get('history',[])}


def aligned_window(fund,primary,benchmark,start,session):
    a,b,c=map(history,(fund,primary,benchmark))
    dates=sorted({d for d in a.keys()|b.keys()|c.keys() if start<=d<=session})
    if not dates or dates[0]!=start:return None,'missing_start'
    # Never choose a later favorable test endpoint. The first 60 transitions
    # are the only evaluation window, regardless of the review execution date.
    dates=dates[:WINDOW+1]
    if len(dates)<WINDOW+1:return None,'collecting'
    for d in dates:
        if any(d not in series or not series[d].get('complete') or not sim.positive(series[d].get('equity')) for series in (a,b,c)):
            return None,'incomplete_window'
        if d!=start and any(series[d].get('gap_before') for series in (a,b,c)):
            return None,'session_gap'
    arrays=[np.array([series[d]['equity'] for d in dates]) for series in (a,b,c)]
    returns=[p[1:]/p[:-1]-1 for p in arrays]
    if any(not np.isfinite(x).all() or (x<=-1).any() for x in returns):return None,'invalid_return'
    return (dates,returns),'aligned'


def evaluate_window(fund,primary,benchmark,start,session,number):
    matched,reason=aligned_window(fund,primary,benchmark,start,session)
    if matched is None:return {'status':reason,'passed':False,'window_start':start}
    dates,(r,p,b)=matched;end=dates[-1]
    buys=[t for t in fund.get('trades',[]) if t.get('side')=='buy' and start<t.get('session','')<=end]
    m=metrics(r);pm=metrics(p);bm=metrics(b)
    # Actual portfolio closing equity, not hypothetical event returns.
    # Joint review requires beating both same-window controls.
    pv_b=centered_pvalue(r-b);pv_p=centered_pvalue(r-p)
    level=cutoff(number,MAX_EXCESS_FAMILY)
    checks={'minimum_fills':len(buys)>=MIN_BUYS,'distinct_buy_dates':len({t['session'] for t in buys})>=MIN_ACTIVE_DAYS,
        'positive_net_return':m['total_return']>0,'beats_passive':m['total_return']>bm['total_return'],
        'beats_primary':m['total_return']>pm['total_return'],'drawdown_limit':m['max_drawdown']>=-MAX_DRAWDOWN,
        'passive_pvalue':pv_b is not None and pv_b<=level,'primary_pvalue':pv_p is not None and pv_p<=level}
    return {'status':'evaluated','passed':all(checks.values()),'checks':checks,'window_start':start,
            'window_end':end,'sessions':WINDOW,'buy_fills':len(buys),'distinct_buy_dates':len({t['session'] for t in buys}),
            'net':m,'primary':pm,'passive':bm,'excess_vs_passive':m['total_return']-bm['total_return'],
            'excess_vs_primary':m['total_return']-pm['total_return'],
            'pvalues':{'passive':pv_b,'primary':pv_p},'allocated_alpha':level,
            'method':'Paired circular block bootstrap of daily return differences; approximate, not proof of alpha.'}


def review_portfolios(governance,family,ledgers,benchmark,store,session):
    records=[];primary=ledgers[sim.PRIMARY[family]]
    for strategy_id in sim.SHADOWS[family]:
        fund=ledgers[strategy_id]
        policy=frozen_policy(strategy_id,store)
        row=governance['strategies'].setdefault(strategy_id,{'status':'collecting','round':0,'cohort':None})
        if policy is None:
            if row['status']=='promoted_research':row['status']='demoted_research'
            row['reason']='awaiting_frozen_model_membership';continue
        version=digest(policy)
        if row.get('cohort') and row['cohort']['policy_id']!=version:
            record={'strategy_id':strategy_id,'reviewed_on':session,'status':'policy_changed',
                    'previous_cohort':row['cohort'],'new_policy_id':version}
            records.append(record);row['cohort']=None;row['status']='demoted_research'
        if row['cohort'] is None:
            if not benchmark.get('invested_session') or not all(x.get('valuation_complete') for x in (fund,primary,benchmark)):
                row['reason']='awaiting_complete_benchmark';continue
            row['cohort']={'start':session,'policy_id':version,'policy':policy,'round':row['round']+1}
            row['reason']='frozen_forward_review';continue
        cohort=row['cohort']
        result=evaluate_window(fund,primary,benchmark,cohort['start'],session,cohort['round'])
        if result['status']=='collecting':
            row['reason']='collecting_frozen_window';continue
        old=row['status']
        # A corrupted/missing window is inconclusive, not performance failure.
        if result['status']!='evaluated':
            status='suspended_research' if old=='promoted_research' else 'inconclusive'
        elif result['passed']:status='promoted_research'
        elif old in ('promoted_research','suspended_research'):status='demoted_research'
        else:status='underperforming' if result['excess_vs_passive']<=0 or result['excess_vs_primary']<=0 else 'inconclusive'
        record={'strategy_id':strategy_id,'reviewed_on':session,'policy_id':version,'round':cohort['round'],
                'previous_status':old,'status':status,'evidence':result,'cohort':cohort,'research_only':True}
        records.append(record)
        row.update(status=status,round=cohort['round'],last_review=record,reason=result['status'])
        # New nonoverlapping future window starts from the review close.
        row['cohort']={'start':session,'policy_id':version,'policy':policy,'round':row['round']+1}
    governance['reviews']=(governance['reviews']+records)[-50:]
    return records


def usable_rows(rows,source,session):
    """Restrict to actual forward, five-session outcomes and v2 schema."""
    return [r for r in rows if r.get('source')==source and r.get('horizon')==5 and
            r.get('prospective') is True and r.get('historical_only') is False and
            r.get('decision_session','')<r.get('entry_session','')<=r.get('exit_session','')<=session and
            (r.get('assessment') or {}).get('version')==alpha.VERSION and
            (r.get('assessment') or {}).get('historical_reconstruction') is False and
            finite(r.get('excess_return')) and finite(r.get('net_return')) and finite(r.get('benchmark_return'))]


def independent_groups(rows):
    """Nonoverlapping entry-to-exit intervals, date-balanced and ticker-deduped."""
    by={}
    for r in sorted(rows,key=lambda r:(r['entry_session'],r['symbol'],r['event_id'])):
        by.setdefault(r['entry_session'],{}).setdefault(r['symbol'],r)
    groups=[];last=''
    for entry,items in sorted(by.items()):
        if entry<=last:continue
        group=list(items.values());last=max(r['exit_session'] for r in group);groups.append(group)
    return groups


def prediction(row,weights):
    a=row['assessment'];source=row['source']
    # Only opportunity/coverage/confidence can change. Preserve all source,
    # timing, risk, provenance, liquidity and research-only exclusions.
    adjustable={'opportunity_below_threshold','insufficient_evidence_coverage','confidence_below_threshold'}
    nonadjustable=any(x not in adjustable for x in a.get('blockers',[]))
    known={p['key']:p['value'] for p in a.get('parts',[]) if p.get('key') in weights and finite(p.get('value'))}
    coverage=sum(weights[k] for k in known)
    provenance=a.get('source_provenance_score')
    confidence=round(.65*coverage+.35*provenance) if finite(provenance) else None
    score=round(sum(weights[k]*v for k,v in known.items())/coverage) if coverage else None
    qualified=(not nonadjustable and coverage>=alpha.MIN_COVERAGE and alpha.REQUIRED[source]<=known.keys() and
               confidence is not None and confidence>=alpha.MIN_CONFIDENCE and score is not None and score>=alpha.BUY)
    return {'opportunity_score':score,'coverage':coverage,'confidence_score':confidence,'qualified':qualified}


def eligible(row,weights):return prediction(row,weights)['qualified']


def stamp_predictions(governance,signals,session):
    """Record the active frozen policy predictions before outcome collection."""
    for signal in signals:
        source=signal.get('source');a=signal.get('source_assessment') or {}
        if source not in SOURCES or a.get('version')!=alpha.VERSION:continue
        state=governance['weight_models'].get(source) or {}
        champion=state.get('champion',alpha.POLICIES[source]);cid=state.get('champion_id',digest(champion))
        row={'source':source,'assessment':a}
        values={'session':session,'champion':{'model_id':cid,**prediction(row,champion)}}
        challenger=state.get('challenger')
        if challenger and session>challenger['frozen_on']:
            values['challenger']={'model_id':challenger['model_id'],**prediction(row,challenger['weights'])}
        signal['weight_predictions']=values


def utilities(groups,weights):
    results=[];buys=0
    for group in groups:
        values=[]
        for r in group:
            chosen=eligible(r,weights);buys+=int(chosen)
            # Compare to passive on every matched event. A rejected event is
            # cash (0 net return), not a fictitious zero excess return.
            values.append((r['net_return'] if chosen else 0.)-r['benchmark_return'])
        results.append(mean(values))
    return results,buys


def candidates(weights):
    for a in sorted(weights):
        for b in sorted(weights):
            if a!=b and weights[a]+5<=45 and weights[b]-5>=5:
                yield {k:v+(5 if k==a else -5 if k==b else 0) for k,v in weights.items()}


def feature_diagnostics(groups,source):
    out={}
    rows=[r for g in groups for r in g]
    for k in alpha.POLICIES[source]:
        pairs=[(p['value'],r['excess_return']) for r in rows for p in r['assessment']['parts']
               if p['key']==k and finite(p.get('value'))]
        if len(pairs)>=20:
            x,y=np.array(pairs).T
            corr=float(np.corrcoef(x,y)[0,1]) if np.std(x)>1e-12 and np.std(y)>1e-12 else None
        else:corr=None
        out[k]={'observations':len(pairs),'pearson_excess_correlation':corr,'diagnostic_only':True}
    return out


def cohort_groups(cohorts,rows,frozen_on,limit):
    """Choose dates by admissions/calendar, never by return availability."""
    selected=[];last='';by_date={}
    for row in rows:by_date.setdefault(row['decision_session'],[]).append(row)
    for d,c in sorted(cohorts.items()):
        if d<=frozen_on:continue
        if c.get('calendar_unresolved'):return None,'calendar_unresolved'
        if not c.get('entry_session') or not c.get('exit_session'):break
        if c['entry_session']<=last:continue
        selected.append(c);last=c['exit_session']
        if len(selected)>=limit:break
    if len(selected)<limit:return None,'collecting'
    groups=[]
    for c in selected:
        if c['excluded'] or c['expired']:return None,'incomplete_admission_or_outcomes'
        if c['resolved']<c['expected']:return None,'collecting'
        actual=by_date.get(c['decision_session'],[])
        if len(actual)!=c['expected']:return None,'learning_sample_incomplete'
        # Equal date, unique issuer ticker; deterministic before looking at return.
        group={}
        for row in sorted(actual,key=lambda r:(r['symbol'],r['event_id'])):group.setdefault(row['symbol'],row)
        groups.append(list(group.values()))
    return groups,'complete'


def stamped_utilities(groups,challenger):
    base=[];proposed=[];nb=npick=0
    for group in groups:
        b=[];p=[]
        for row in group:
            predictions=row.get('weight_predictions') or {}
            old=predictions.get('champion') or {};new=predictions.get('challenger') or {}
            if (predictions.get('session')!=row['decision_session'] or old.get('model_id')!=challenger['baseline_id'] or
                new.get('model_id')!=challenger['model_id'] or type(old.get('qualified')) is not bool or type(new.get('qualified')) is not bool):
                return None
            nb+=int(old['qualified']);npick+=int(new['qualified'])
            b.append((row['net_return'] if old['qualified'] else 0.)-row['benchmark_return'])
            p.append((row['net_return'] if new['qualified'] else 0.)-row['benchmark_return'])
        base.append(mean(b));proposed.append(mean(p))
    return base,proposed,nb,npick


def review_weights(governance,rows,session,cohorts=None):
    records=[]
    for source in SOURCES:
        state=governance['weight_models'].setdefault(source,{'round':0,'champion':dict(alpha.POLICIES[source]),
            'champion_id':digest(alpha.POLICIES[source]),'challenger':None,'last_review':None,'last_training_end':None})
        available=usable_rows(rows,source,session)
        challenger=state['challenger']
        if challenger:
            # A test consists only of fully subsequent decision cohorts.
            test,reason=cohort_groups((cohorts or {}).get(source,{}),available,challenger['frozen_on'],TEST_GROUPS)
            if reason=='collecting':continue
            stamped=stamped_utilities(test,challenger) if test else None
            if stamped is None:
                record={'source':source,'type':'weight_review','reviewed_on':session,'round':challenger['round'],
                        'challenger':challenger,'accepted':False,'status':'inconclusive',
                        'reason':reason if test is None else 'missing_frozen_predictions','research_only':True,'primary_weights_changed':False}
                state.update(round=challenger['round'],challenger=None,last_review=record,last_training_end=session)
                records.append(record);continue
            baseline,proposed,nb,npick=stamped
            diffs=[v-u for u,v in zip(baseline,proposed)]
            pv=centered_pvalue(diffs,block=3);level=cutoff(challenger['round'],len(SOURCES))
            n=sum(map(len,test))
            accepted=n>=MIN_EVENTS and nb>=5 and npick>=5 and mean(proposed)>0 and mean(diffs)>=.002 and pv is not None and pv<=level
            record={'source':source,'type':'weight_review','reviewed_on':session,'round':challenger['round'],
                    'challenger':challenger,'accepted':accepted,'test_events':n,'nonoverlapping_groups':len(test),
                    'baseline_buys':nb,'challenger_buys':npick,'baseline_mean_excess':mean(baseline),
                    'challenger_mean_excess':mean(proposed),'mean_improvement':mean(diffs),'pvalue':pv,'allocated_alpha':level,
                    'test_start':test[0][0]['entry_session'],'test_end':max(r['exit_session'] for r in test[-1]),
                    'status':'evaluated','research_only':True,'primary_weights_changed':False}
            if accepted:
                state['champion']=dict(challenger['weights']);state['champion_id']=challenger['model_id']
            state.update(round=challenger['round'],challenger=None,last_review=record,last_training_end=session)
            records.append(record);continue
        # Do not repeatedly search the identical training set every close.
        # Only complete decision-date cohorts enter training. Retained row
        # truncation, missing bars and capacity exclusions remain visible.
        counts=(cohorts or {}).get(source,{})
        by_date={}
        for r in available:by_date.setdefault(r['decision_session'],[]).append(r)
        complete=[r for d,items in by_date.items() if (c:=counts.get(d)) and c['expected']==c['resolved']==len(items)
                  and not c['excluded'] and not c['expired'] for r in items]
        groups=independent_groups(complete)[-30:]
        if len(groups)<TRAIN_GROUPS or sum(map(len,groups))<MIN_EVENTS:continue
        end=max(r['exit_session'] for r in groups[-1])
        if state['last_training_end'] is not None and end<=state['last_training_end']:continue
        state['last_training_end']=end
        state['feature_diagnostics']=feature_diagnostics(groups,source)
        baseline,nb=utilities(groups,state['champion'])
        if nb<5:continue
        choices=[]
        for w in candidates(state['champion']):
            scores,n=utilities(groups,w);improvement=mean(scores)-mean(baseline)
            if n>=5 and improvement>=.001:choices.append((improvement,digest(w),w,n))
        if not choices:continue
        improvement,model_id,weights,n=max(choices,key=lambda x:(x[0],x[1]))
        frozen={'model_id':model_id,'baseline_id':state['champion_id'],'baseline':dict(state['champion']),
                'weights':weights,'frozen_on':session,'round':state['round']+1,
                'training_end':end,'training_events':sum(map(len,groups)),'training_groups':len(groups),
                'training_improvement':improvement,'training_buys':n,'research_only':True}
        state['challenger']=frozen
        records.append({'source':source,'type':'weight_freeze','reviewed_on':session,'challenger':frozen})
    governance['reviews']=(governance['reviews']+records)[-50:]
    return records


def summary(state):
    return {'version':VERSION,'strategies':state['strategies'],'weight_models':state['weight_models'],
            'recent_reviews':state['reviews'][-10:],
            'promotion_policy':{'matched_sessions':WINDOW,'minimum_buys':MIN_BUYS,'minimum_distinct_buy_dates':MIN_ACTIVE_DAYS,
                'max_drawdown':MAX_DRAWDOWN,'controls':['existing primary','fixed passive benchmark'],
                'multiple_testing':'Summable sequential alpha allocation, Bonferroni across fixed challenger universe; paired block bootstrap approximation.'},
            'weight_policy':{'training_groups':TRAIN_GROUPS,'test_groups':TEST_GROUPS,'minimum_events':MIN_EVENTS,
                'horizon':5,'no_overlapping_entry_exit_groups':True,'maximum_weight_shift':5},
            'research_only':True,'primary_allocation_changed':False,'broker_authorized':False}

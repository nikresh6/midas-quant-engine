"""Explainable multivariate historical twins. Research-only, causal price inputs.

The frozen analogue bank and scale are fitted to the initial 55% only. Price
states describe the fixed five-ETF universe; ETF breadth is not stock breadth.
Unverified publication vintages are intentionally excluded from distances.
"""
from hashlib import sha256
import json
import numpy as np
from .core import signal, metrics, Strategy

VERSION='market-fingerprint-v1'
FEATURES=('20-session momentum','63-session momentum','200-session trend',
          '20-session volatility','252-session drawdown','63-session SPY correlation',
          'Five-ETF trend breadth proxy','20-session volume ratio')
RULES=(Strategy('Trend 20/80','trend',20,80),Strategy('Pullback 5/30','reversion',5,30),
       Strategy('Momentum 40/120','momentum',40,120),Strategy('Breakout 20/90','breakout',20,90))


def aligned(data):
    if len(data)!=5:
        raise ValueError('All five ETF histories required')
    maps={s:{b['t'][:10]:b for b in rows} for s,rows in data.items()}
    if any(len(m)!=len(data[s]) for s,m in maps.items()):
        raise ValueError('Duplicate market sessions')
    dates=sorted(set.intersection(*(set(v) for v in maps.values())))
    if len(dates)<600:
        raise ValueError('At least 600 common completed sessions required')
    arrays={s:np.asarray([m[d]['c'] for d in dates],dtype=float) for s,m in maps.items()}
    if any(not np.isfinite(p).all() or (p<=0).any() for p in arrays.values()):
        raise ValueError('Invalid close series')
    return dates, arrays, maps


def state(p,spy,t,breadth,volume):
    own=p[t-63+1:t+1]/p[t-63:t]-1
    ref=spy[t-63+1:t+1]/spy[t-63:t]-1
    correlation=float(np.corrcoef(own,ref)[0,1]) if np.std(own)>1e-12 and np.std(ref)>1e-12 else 0.
    v=volume[t-19:t+1]
    volume_ratio=float(np.mean(v)/np.mean(volume[t-62:t+1])-1) if np.mean(volume[t-62:t+1])>0 else 0.
    return [p[t]/p[t-20]-1,p[t]/p[t-63]-1,p[t]/np.mean(p[t-199:t+1])-1,
            float(np.std(own[-20:],ddof=1)*np.sqrt(252)),p[t]/max(p[t-251:t+1])-1,
            correlation,breadth[t],volume_ratio]


def build(data, training_count=None):
    dates,prices,maps=aligned(data)
    count=int(len(dates)*.55) if training_count is None else training_count
    if type(count) is not int or not 315<count<=int(len(dates)*.55):
        raise ValueError('Invalid frozen market-state boundary')
    breadth=np.zeros(len(dates))
    for p in prices.values():
        averages=np.convolve(p,np.ones(200)/200,mode='valid')
        breadth[199:]+=(p[199:]>averages)/5
    output={}
    for symbol,p in prices.items():
        volume=np.array([float(maps[symbol][d].get('v') or 0) for d in dates])
        volume_available=bool(np.all(volume[200:]>0))
        x=np.array([state(p,prices['SPY'],t,breadth,volume) for t in range(252,len(p))])
        # Entire query feature set is causal. Scale and bank stop at frozen train.
        bank_end=count-252-64
        bank=x[:bank_end]
        center=np.median(bank,axis=0)
        scale=np.maximum(np.quantile(bank,.75,axis=0)-np.quantile(bank,.25,axis=0),[.01,.02,.02,.01,.02,.1,.2,.1])
        active=list(range(8 if volume_available else 7))
        output[symbol]={'x':x,'scale':scale,'center':center,'bank_end':bank_end,'active':active}
    digest=sha256(json.dumps({s:[float(v) for v in p[:count]] for s,p in prices.items()},sort_keys=True).encode()).hexdigest()
    return dates,prices,output,{'version':VERSION,'training_count':count,'training_end':dates[count-1],
                              'training_hash':digest,'feature_names':FEATURES}


def nearest(item,t,count=5):
    query=item['x'][t-252]
    active=item['active']
    end=min(item['bank_end'],t-252-64)
    distances=np.sqrt(np.mean(((item['x'][:end,active]-query[active])/item['scale'][active])**2,axis=1))
    picks=[]
    for i in np.argsort(distances,kind='stable'):
        anchor=int(i)+252
        if all(abs(anchor-a)>=64 for a,_ in picks):
            picks.append((anchor,float(distances[i])))
        if len(picks)==count:
            break
    return picks


def historical_twins(data, model=None):
    dates,p,features,metadata=build(data,(model or {}).get('training_count'))
    if model and (metadata['training_hash']!=model.get('training_hash') or metadata['training_end']!=model.get('training_end')):
        raise ValueError('Market-state training vintage changed; review before refitting')
    output={}
    for symbol,prices in p.items():
        item=features[symbol]
        q=item['x'][-1]
        positions=np.asarray([signal(s,prices) for s in RULES])
        matches=[]
        selected=nearest(item,len(dates)-1)
        for anchor,distance in selected:
            historical=item['x'][anchor-252]
            difference=np.abs((historical-q)/item['scale'])
            order=sorted(item['active'],key=lambda j:difference[j])
            next_returns={str(h):float(prices[anchor+h+1]/prices[anchor+1]-1) if anchor+h+1<len(prices) else None for h in (5,21,63)}
            rule_outcomes=[]
            for i,s in enumerate(RULES):
                held=positions[i,anchor:anchor+21]
                raw=prices[anchor+2:anchor+23]/prices[anchor+1:anchor+22]-1
                # Full-bar delay, conservative per-active-session round trip.
                earned=held*(raw-.0016)
                rule_outcomes.append({'name':s.name,'family':s.family,'net_21_session_return':float(np.prod(1+earned)-1),
                                      'qualified':False,'evidence':'One descriptive episode; not promotion evidence'})
            matches.append({'date':dates[anchor],'distance':distance,'similarity':round(100/(1+distance),1),
                            'similarity_definition':'100/(1+standardized RMS distance), not a probability',
                            'matching_characteristics':[FEATURES[j] for j in order[:3]],
                            'important_differences':[FEATURES[j] for j in order[-2:]],
                            'regime':('Elevated volatility' if historical[3]>.25 else 'Uptrend' if historical[2]>0 else 'Defensive trend'),
                            'features':dict(zip(FEATURES,map(float,historical))),
                            'subsequent_market_returns':next_returns,
                            'entry_date':dates[anchor+1],'outcome_known_by':dates[anchor+64],
                            'strategies':sorted(rule_outcomes,key=lambda x:-x['net_21_session_return'])})
        groups=[]
        for i,s in enumerate(RULES):
            outcomes=[next(x for x in m['strategies'] if x['family']==s.family)['net_21_session_return'] for m in matches]
            if outcomes:
                mean=float(np.mean(outcomes)); se=float(np.std(outcomes,ddof=1)/np.sqrt(len(outcomes))) if len(outcomes)>1 else None
                groups.append({'rule':s.family,'matches':len(outcomes),'mean':mean,'standard_error':se,
                               'lower_heuristic':mean-2*se if se is not None else None,'qualified':False})
        output[symbol]={'asof':dates[-1],'features':dict(zip(FEATURES,map(float,q))),
                        'included_features':[FEATURES[i] for i in item['active']],
                        'matches':matches,'pooled_strategy_evidence':groups,
                        'unavailable_features':['Publication-vintage macro inputs','Constituent-level stock breadth']+([] if 7 in item['active'] else ['Volume-based liquidity proxy']),
                        'paper_selection_enabled':False,'validation_status':'Research only; baseline evaluation and forward qualification required',
                        'model':metadata,'notes':'Fixed ETF universe; closest matches within the frozen reference bank through '+metadata['training_end']+'. At least 64 sessions between episodes. Historical similarity is not predictive certainty.'}
    return output,metadata


def walk_forward(data, max_decisions=252):
    """Frozen-bank decisions against training-selected fixed and cash controls.

    Each day's historical outcome labels are known before its decision. The
    inspected historical test is diagnostic and cannot become untouched OOS.
    """
    dates,p,items,meta=build(data)
    result={}
    for symbol,prices in p.items():
        item=items[symbol]
        positions=np.asarray([signal(s,prices) for s in RULES])
        raw=prices[2:]/prices[1:-1]-1
        rule_net=positions[:,:-2]*(raw-.0016)
        end=meta['training_count']-2
        fixed=int(np.argmax([np.prod(1+r[200:end])-1 for r in rule_net]))
        lo=max(meta['training_count'],len(prices)-max_decisions-2)
        earned=[]
        for t in range(lo,len(prices)-2):
            matches=nearest(item,t)
            if len(matches)<5:
                earned.append(0.);continue
            outcomes=np.array([[np.prod(1+rule_net[i,a:a+21])-1 for i in range(len(RULES))] for a,_ in matches])
            local=outcomes.mean(axis=0)-2*outcomes.std(axis=0,ddof=1)/np.sqrt(len(matches))
            winner=int(np.argmax(local))
            earned.append(float(rule_net[winner,t]) if local[winner]>0 else 0.)
        if len(earned)>=30:
            matching=metrics(earned); baseline=metrics(rule_net[fixed,lo:len(prices)-2]);bh_returns=raw[lo:len(prices)-2].copy();bh_returns[0]-=.0008;bh=metrics(bh_returns)
            result[symbol]={'matching':matching,'fixed_rule':RULES[fixed].family,'fixed':baseline,'buy_hold':bh,
                            'cash':metrics(np.zeros(len(earned))),'first_decision':dates[lo],'last_decision':dates[-3],
                            'beats_fixed_sharpe':matching['sharpe']>baseline['sharpe'],
                            'active_outcomes':int(np.count_nonzero(earned)),
                            'activity_sufficient':int(np.count_nonzero(earned))>=20,
                            'value_demonstrated':False,
                            'independent_holdout':False,'paper_qualified':False}
    return {'version':VERSION,'model':meta,'results':result,'max_decisions':max_decisions,
            'cost_model':'One full bar delay, 16bps each active session; same for matcher/fixed',
            'status':'diagnostic_only'}

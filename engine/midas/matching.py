"""Frozen-training market analogues. Research only; no broker side effects."""
from hashlib import sha256
import json
import numpy as np
from .core import Strategy, signal, metrics, bootstrap_stress

VERSION = 'analog-v1'
HORIZON = 5
NEIGHBORS = 12
MIN_MATCHES = 8
SEPARATION = 10
MAX_DISTANCE = 2.0
ROUND_TRIP_COST = .0016
RULES = (
    Strategy('trend', 'trend', 20, 80),
    Strategy('reversion', 'reversion', 5, 30),
    Strategy('breakout', 'breakout', 20, 90),
    Strategy('momentum', 'momentum', 40, 120),
    Strategy('volatility', 'volatility', 20, 90),
)
FEATURE_NAMES = ('20-session return', '63-session return',
                 '20-session annualized volatility', '63-session drawdown')

def prices_and_dates(bars):
    if len(bars) < 400:
        raise ValueError('Matching requires at least 400 completed bars')
    dates = [b['t'][:10] for b in bars]
    p = np.asarray([b['c'] for b in bars], dtype=float)
    if p.ndim != 1 or dates != sorted(set(dates)) or not np.isfinite(p).all() or (p <= 0).any():
        raise ValueError('Matching requires ordered unique sessions and positive prices')
    return p, dates

def features(p, t):
    if t < 63:
        raise ValueError('Feature warmup requires 64 closes')
    changes = p[t-20+1:t+1] / p[t-20:t] - 1
    return np.array([p[t]/p[t-20]-1, p[t]/p[t-63]-1,
                     np.std(changes, ddof=1)*np.sqrt(252),
                     p[t]/max(p[t-62:t+1])-1])

def rule_positions(p):
    return np.asarray([signal(s, p) for s in RULES])

def fit(bars, training_count=None):
    """Use first 55% only, including scaler and fully matured forward labels."""
    p, dates = prices_and_dates(bars)
    boundary = int(len(p)*.55) if training_count is None else training_count
    if type(boundary) is not int or not 0 < boundary <= int(len(p)*.55):
        raise ValueError('Invalid frozen matching boundary')
    p = p[:boundary]
    # Signal at t -> enter at close t+1 -> first earned return ends t+2.
    # Charge a conservative round trip each active day, including in controls.
    pos = rule_positions(p)
    anchors = list(range(120, boundary-HORIZON-1, HORIZON))
    if len(anchors) < MIN_MATCHES:
        raise ValueError('Insufficient completed training analogues')
    x = np.array([features(p,t) for t in anchors])
    mean, scale = x.mean(axis=0), np.maximum(x.std(axis=0), .0001)
    y=[]
    for t in anchors:
        earned=pos[:,t:t+HORIZON]*(p[t+2:t+HORIZON+2]/p[t+1:t+HORIZON+1]-1-ROUND_TRIP_COST)
        y.append(np.prod(1+earned,axis=1)-1)
    model={'version':VERSION,'training_count':boundary,'training_end':dates[boundary-1],
           'training_sha256':sha256(p.tobytes()).hexdigest(),
           'anchors':anchors,'dates':[dates[t] for t in anchors],
           'label_end_dates':[dates[t+HORIZON+1] for t in anchors],
           'mean':mean.tolist(),'scale':scale.tolist(),
           'features':x.tolist(),'outcomes':np.array(y).tolist(),
           'rules':[s.family for s in RULES], 'neighbors':NEIGHBORS,
           'max_distance':MAX_DISTANCE,'separation':SEPARATION,
           'round_trip_cost':ROUND_TRIP_COST}
    model['id']=VERSION+'-'+sha256(json.dumps(model,sort_keys=True).encode()).hexdigest()[:16]
    return model

def choose(model, p, dates, t, positions=None):
    if dates[t] <= model['training_end']:
        raise ValueError('Decision must follow frozen training period')
    query=features(p,t)
    x=np.asarray(model['features'])
    distance=np.sqrt(np.mean(((x-query)/np.asarray(model['scale']))**2,axis=1))
    selected=[]
    # Stable ordering and temporal thinning prevent 12 adjacent days pretending
    # to be 12 distinct episodes. This still does not imply independence.
    for i in np.argsort(distance,kind='stable'):
        if distance[i] > MAX_DISTANCE:
            break
        if model['label_end_dates'][i] >= dates[t]:
            continue
        if all(abs(model['anchors'][i]-model['anchors'][j])>=SEPARATION for j in selected):
            selected.append(int(i))
        if len(selected)==NEIGHBORS:
            break
    result={'model_id':model['id'],'date':dates[t], 'features':dict(zip(FEATURE_NAMES,query.tolist())),
            'matches':[{'date':model['dates'][i],'label_end':model['label_end_dates'][i],
                        'distance':float(distance[i])} for i in selected],
            'match_count':len(selected),'signal':0.,'selected_rule':'cash','scores':[],
            'reason':'Too few similar historical episodes'}
    if len(selected)<MIN_MATCHES:
        return result
    y=np.asarray(model['outcomes'])[selected]
    # Shrink each local mean toward zero with an uncertainty penalty.
    # A heuristic, not a calibrated confidence interval or probability.
    scores=y.mean(axis=0)-y.std(axis=0,ddof=1)/np.sqrt(len(selected))
    result['scores']=[{'rule':s.family,'mean_5_session_return':float(y[:,i].mean()),
                       'penalized_score':float(scores[i])} for i,s in enumerate(RULES)]
    winner=int(np.argmax(scores))
    if scores[winner]<=0:
        result['reason']='No positive cost-adjusted analogue score'
        return result
    current=positions[:,t] if positions is not None else rule_positions(p[:t+1])[:,-1]
    result.update(selected_rule=RULES[winner].family,signal=float(current[winner]),
                  reason='Historical analogue winner' if current[winner] else 'Chosen rule currently holds cash')
    return result

def rule_condition(rule,p):
    """Exact inequalities of core.signal on the frozen decision close."""
    current=float(p[-1])
    s=next((x for x in RULES if x.family==rule),None)
    if s is None:return None
    fast=float(np.mean(p[-s.fast:]));slow=float(np.mean(p[-s.slow:]))
    def test(label,left,op,right):
        return {'condition':label,'left':float(left),'operator':op,'right':float(right),
                'passed':bool(left>right if op=='>' else left<right)}
    if rule=='trend':return [test('20-session SMA > 80-session SMA',fast,'>',slow)]
    if rule=='reversion':return [test('Close < 5-session SMA',current,'<',fast),test('Close > 94% of 30-session SMA',current,'>',slow*.94)]
    high=float(np.max(p[-s.fast-1:-1]))
    if rule=='breakout':return [test('Close > previous 20-session high',current,'>',high),test('Close > 90-session SMA',current,'>',slow)]
    if rule=='momentum':return [test('Close > close 40 sessions ago',current,'>',p[-s.fast-1]),test('Close > first close in 120-session window',current,'>',p[-s.slow])]
    if rule=='volatility':
        w=p[-s.slow:];vol=float(np.std(w[1:]/w[:-1]-1)*np.sqrt(252))
        return [test('Close > previous 20-session high',current,'>',high),test('Annualized volatility > 0.06',vol,'>',.06),test('Annualized volatility < 0.35',vol,'<',.35)]
    return None

def explain_decision(saved):
    """Only persisted evidence; missing older operands stay missing."""
    rule=saved.get('selected_rule','cash')
    scores=[x for x in saved.get('scores',[]) if isinstance(x,dict) and type(x.get('penalized_score')) in (int,float)]
    selected=next((x for x in scores if x.get('rule')==rule),None)
    best=max(scores,key=lambda x:x['penalized_score'],default=None)
    n=saved.get('match_count')
    summary=str(saved.get('reason') or 'Frozen binary signal; mathematical detail unavailable')
    if isinstance(n,int):summary=f'{n} analogues; '+summary
    if selected:summary+=f"; {rule} score {100*selected['penalized_score']:.2f}%"
    elif best:summary+=f"; best score {100*best['penalized_score']:.2f}%"
    operands=saved.get('rule_condition')
    return {'summary':summary,'selected_rule':rule,'match_count':n,'minimum_matches':MIN_MATCHES,
            'maximum_distance':MAX_DISTANCE,'separation_sessions':SEPARATION,'features':saved.get('features'),
            'matches':saved.get('matches',[]),'scores':scores,'selected_score':selected,'rule_condition':operands,
            'score_formula':'mean 5-session net return minus sample standard deviation / sqrt(number of analogues)',
            'rule_operands_recorded':operands is not None,'signal':saved.get('signal'),
            'reason':saved.get('reason'),'decision_session':saved.get('date')}

def evaluate(bars, simulations=10000, model=None):
    p,dates=prices_and_dates(bars)
    model=model or fit(bars)
    # Frozen labels/scaler must never be compared with a different training
    # price vintage. Adjustments can legitimately revise history; require
    # explicit review instead of silently refitting or inheriting evidence.
    count=model.get('training_count')
    if (type(count) is not int or not 1<=count<=int(len(p)*.55) or
            dates[count-1]!=model.get('training_end') or
            sha256(p[:count].tobytes()).hexdigest()!=model.get('training_sha256')):
        raise ValueError('Frozen training history mismatch; review price vintage before continuing')
    pos=rule_positions(p)
    start=next((i for i,d in enumerate(dates) if d>model['training_end']),len(dates))
    if len(p)-start<100:
        raise ValueError('Insufficient post-training observations')
    decisions=[choose(model,p,dates,t,pos) for t in range(start,len(p))]
    decisions[-1]['rule_condition']=rule_condition(decisions[-1]['selected_rule'],p)
    # No outcomes from the decision bar or the immediately following bar.
    held=np.array([d['signal'] for d in decisions[:-2]])
    raw=p[start+2:]/p[start+1:-1]-1
    net=held*(raw-ROUND_TRIP_COST)
    controls=pos[:,start:-2]*(raw-ROUND_TRIP_COST)
    unconditional=np.asarray(model['outcomes']).mean(axis=0)
    fixed=int(np.argmax(unconditional))
    enough=int(np.count_nonzero(held))>=20 and int(np.count_nonzero((held>0)&~np.r_[False,held[:-1]>0]))>=5
    stress=bootstrap_stress(net,n=simulations) if enough else {'simulations':0,'sharpe_p05':None,'status':'INSUFFICIENT_ACTIVITY'}
    stats=metrics(net)
    control=metrics(controls[fixed])
    gates={'positive_return':stats['total_return']>0,'drawdown':stats['max_drawdown']>-.10,
           'stress':stress['sharpe_p05'] is not None and stress['sharpe_p05']>0,
           'beats_fixed_rule':stats['sharpe']>control['sharpe'],'sufficient_activity':enough}
    return {'model_id':model['id'],'version':VERSION,'training_end':model['training_end'],
            'training_count':model['training_count'],'first_bar':dates[0],'last_bar':dates[-1],
            'bars':len(p),'holdout_start':dates[start+2],
            'historical':stats,'stress':stress,'gates':gates,
            'historical_gates_passed':all(gates.values()),
            'fixed_control':{'rule':RULES[fixed].family,'metrics':control},
            'buy_hold':metrics(raw-np.r_[.0008,np.zeros(len(raw)-1)]),
            'cash':metrics(np.zeros(len(raw))),
            'latest':decisions[-1], 'independent_program_holdout':False,
            'price_adjustment_independently_verified':False,
            'status':'RESEARCH_ONLY','promotion':False,
            'forward_sessions_required':60,
            'execution_model':'One full bar delay, daily round-trip cost 16 bps; no broker fills'}

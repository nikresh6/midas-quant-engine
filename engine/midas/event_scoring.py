"""Versioned, heuristic alternative-data scores. Not probabilities or validated alpha."""
from datetime import date, timedelta
from math import isfinite, log10

VERSION='event-score-v2'
BUY=75
WATCH=55
MIN_COVERAGE=75
WEIGHTS={'impact':30,'freshness':25,'source':20,'confirmation':15,'reaction':10}
LABELS={'impact':'Financial significance','freshness':'How recent it is','source':'Source reliability',
        'confirmation':'Other supporting reports','reaction':'Recent stock price move'}

def positive(x):
    return isinstance(x,(float,int)) and not isinstance(x,bool) and isfinite(x) and x>0

def bounded(x):
    return max(0.,min(100.,float(x)))

def score_event(event,day,revenue=None,other_sources=(),price_change=None,confirmation_checked=False,weights=None,weight_version='baseline-v1'):
    """Only evidence available at the decision time. Missing factors are excluded,
    not invented; at least 75% of the fixed weight must be measured to buy.
    Award dates and absolute amounts are conservative proxies, explicitly labeled.
    """
    weights=weights or WEIGHTS
    parts=[]
    def add(key,value,note,proxy=False):
        parts.append({'key':key,'label':LABELS[key],'weight':weights[key],
                      'value':round(bounded(value),1) if value is not None else None,
                      'note':note,'proxy':proxy})
    amount=event.get('amount')
    source=event.get('source')
    is_award=source=='USAspending'
    is_insider=source=='SEC Form 4'
    if is_award and positive(amount) and positive(revenue):
        ratio=amount/revenue
        add('impact',100*min(1,ratio/.10),f'Contract amount is {ratio:.2%} of latest available annual revenue; obligation is not realized revenue.')
    elif is_award and positive(amount):
        add('impact',min(80,50+20*log10(amount/100_000_000)),
            'Based on contract dollars only. Annual revenue unavailable; score capped at 80.',True)
    elif is_insider and positive(amount):
        add('impact',min(90,55+25*log10(amount/100_000)),
            'Based on reported purchase dollars; personal wealth and usual buying behavior unknown.',True)
    else:add('impact',None,'Financial amount not verified.')
    try:
        age=(day-date.fromisoformat(event['event_date'])).days
        if age<0:raise ValueError('future event')
        if is_award:
            add('freshness',max(0,70-4*age),f'Contract action date is {age} days old. Actual publication date is unknown; first observation is not publication.',True)
        elif is_insider:
            add('freshness',max(0,100-10*age),f'SEC filing date is {age} days old; trade itself may be older.')
        else:add('freshness',None,'Publication date unavailable.')
    except (ValueError,KeyError,TypeError):add('freshness',None,'No usable date.')
    add('source',95 if is_insider else 90 if is_award else None,
        'Official government record; fixed reliability rubric, not a probability.' if (is_award or is_insider) else 'Unknown source.')
    independent=sorted(set(other_sources)-{source})
    if independent:add('confirmation',100,'Other recent source: '+', '.join(independent)+'.')
    elif confirmation_checked:add('confirmation',0,'No independent supporting report found in the available sources.')
    else:add('confirmation',None,'Other sources are not fully connected or checked.')
    if isinstance(price_change,(int,float)) and not isinstance(price_change,bool) and isfinite(price_change):
        # Penalize a sharp move in either direction; not proof of a priced-in event.
        add('reaction',100-1000*abs(price_change),f'Stock moved {price_change:+.2%} over its recent five-session window; not necessarily since this report.',True)
    else:add('reaction',None,'Recent price change unavailable.')
    measured=[p for p in parts if p['value'] is not None]
    coverage=sum(p['weight'] for p in measured)
    score=round(sum(p['weight']*p['value'] for p in measured)/coverage) if coverage else None
    required=all(any(p['key']==k and p['value'] is not None for p in measured) for k in ('impact','freshness','source'))
    eligible=required and (not is_award or positive(revenue)) and not event.get('research_only')
    blockers=[]
    if not required:blockers.append('Required impact, freshness or source evidence missing')
    if is_award and not positive(revenue):blockers.append('Point-in-time annual revenue unavailable; dollar-only proxy is research evidence')
    if event.get('research_only'):blockers.append('Research-only source')
    if coverage<MIN_COVERAGE:blockers.append('Insufficient measured evidence')
    qualified=score is not None and score>=BUY and coverage>=MIN_COVERAGE and eligible
    decision='buy' if qualified else 'watch' if score is not None and score>=WATCH else 'pass'
    return {'version':VERSION,'weight_version':weight_version,'score':score,'coverage':coverage,'decision':decision,'parts':parts,
            'buy_threshold':BUY,'minimum_coverage':MIN_COVERAGE,'scored_on':day.isoformat(),
            'eligible':eligible,'blockers':blockers,'annual_revenue':revenue if positive(revenue) else None,
            'amount_to_annual_revenue':amount/revenue if is_award and positive(amount) and positive(revenue) else None,
            'note':'Experimental rule-based score, not a probability of profit. Missing inputs are excluded and disclosed.'}

def revenue_from_facts(payload,day):
    """Latest full-year revenue filed by the observation date, never a later filing."""
    facts=payload.get('facts',{}).get('us-gaap',{})
    candidates=[]
    for tag in ('RevenueFromContractWithCustomerExcludingAssessedTax','Revenues','SalesRevenueNet'):
        for item in facts.get(tag,{}).get('units',{}).get('USD',[]):
            try:
                start=date.fromisoformat(item['start']);end=date.fromisoformat(item['end']);filed=date.fromisoformat(item['filed'])
                if item.get('form') not in ('10-K','10-K/A') or not 330<=(end-start).days<=380 or not end<=filed<=day or (day-end).days>550 or not positive(item.get('val')):continue
                candidates.append((end,filed,item['val']))
            except (KeyError,TypeError,ValueError):continue
    return max(candidates,key=lambda x:(x[0],x[1]))[2] if candidates else None

def recent_moves(broker,symbols,day,now):
    if not symbols:return {}
    result=broker.get('/v2/stocks/bars',data=True,params={'symbols':','.join(sorted(symbols)),
        'timeframe':'1Day','start':str(day-timedelta(days=16))+'T00:00:00Z','end':now.isoformat(),
        'adjustment':'all','feed':'iex','limit':1000,'sort':'asc'})
    if result.get('next_page_token'):return {}
    out={}
    for symbol,rows in result.get('bars',{}).items():
        closes={b['t'][:10]:b['c'] for b in rows if b.get('t') and b['t'][:10]<=str(day) and positive(b.get('c'))}
        seq=sorted(closes.items())
        if len(seq)>=6 and seq[-1][0]==str(day):out[symbol]=seq[-1][1]/seq[-6][1]-1
    return out

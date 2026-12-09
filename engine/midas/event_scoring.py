"""Versioned, heuristic alternative-data scores. Not probabilities or validated alpha."""
from datetime import date, timedelta
from math import isfinite, log10

VERSION='event-score-v1'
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
        add('impact',100*min(1,ratio/.10),f'Listed contract is {ratio:.2%} of reported annual revenue; not necessarily new revenue.')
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
            add('freshness',max(0,70-4*age),f'Contract start date is {age} days old. Actual publication date is unknown.',True)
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
    qualified=score is not None and score>=BUY and coverage>=MIN_COVERAGE and required
    decision='buy' if qualified else 'watch' if score is not None and score>=WATCH else 'pass'
    return {'version':VERSION,'weight_version':weight_version,'score':score,'coverage':coverage,'decision':decision,'parts':parts,
            'buy_threshold':BUY,'minimum_coverage':MIN_COVERAGE,'scored_on':day.isoformat(),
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

def recent_moves(broker,symbols,day,now,context=None):
    """Bounded adjusted IEX prices; liquidity is a conservative feed proxy."""
    from statistics import median,stdev
    from math import sqrt
    if not symbols:return {}
    if len(symbols)>25:
        out={};ordered=sorted(symbols)
        for i in range(0,len(ordered),25):
            try:out.update(recent_moves(broker,set(ordered[i:i+25]),day,now,context))
            except Exception:continue
        return out
    result=broker.get('/v2/stocks/bars',data=True,params={'symbols':','.join(sorted(symbols)),
        'timeframe':'1Day','start':str(day-timedelta(days=35))+'T00:00:00Z','end':now.isoformat(),
        'adjustment':'all','feed':'iex','limit':1000,'sort':'asc'})
    if result.get('next_page_token'):return {}
    out={}
    for symbol,rows in result.get('bars',{}).items():
        if symbol not in symbols:continue
        bars={b['t'][:10]:b for b in rows if b.get('t') and b['t'][:10]<=str(day) and positive(b.get('c'))}
        seq=sorted(bars.items())
        if len(seq)<6 or seq[-1][0]!=str(day):continue
        out[symbol]=seq[-1][1]['c']/seq[-6][1]['c']-1
        if context is not None:
            window=[b for _,b in seq[-20:]]
            turnover=[b['c']*b['v'] for b in window if positive(b.get('v')) and isfinite(b['c']*b['v'])]
            dollar=median(turnover) if len(turnover)==20 else None
            last=seq[-1][1]['c']
            ret=[b['c']/a['c']-1 for a,b in zip(window,window[1:])]
            vol=stdev(ret)*sqrt(252) if len(ret)==19 else None
            context[symbol]={'asof':str(day),'feed':'IEX','close':last,'sessions':len(window),
                             'annualized_volatility_20':vol,
                             'median_daily_dollar_volume_20':dollar,
                             'liquidity_proxy_passed':bool(dollar is not None and dollar>=250000 and last>=2),
                             'note':'Partial-exchange dollar volume proxy, not consolidated market liquidity. New issuers require 20 valid daily observations, $2 close and $250k median IEX dollar turnover.'}
    return out

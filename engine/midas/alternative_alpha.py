"""Frozen source-specific alternative alpha hypotheses, not validated probabilities.

The v1 score and learning histories remain independent controls. This module
does not place broker orders or optimize weights using forward outcomes.
"""
from datetime import date,datetime,timedelta
from math import isfinite,log10
from zoneinfo import ZoneInfo
from .event_scoring import positive,bounded

VERSION='alternative-alpha-v2'
NY=ZoneInfo('America/New_York')
MIN_COVERAGE=75
MIN_CONFIDENCE=75
MAX_RISK=75
BUY=75
WATCH=55
POLICIES={
 'USAspending':{'materiality':35,'incremental_obligation':20,'novelty':20,'reaction':15,'corroboration':10},
 'SEC Form 4':{'purchase_significance':30,'seniority':20,'cluster':20,'fundamentals':15,'timing_reaction':15},
 'Congressional disclosures':{'disclosure_freshness':30,'purchase_size':25,'corroboration':20,'transaction_recency':15,'reaction':10},
 'SEC 8-K':{'filing_freshness':30,'material_item':35,'corroboration':20,'reaction':15},
}
SHADOWS={'alternative-contract-v2':'USAspending','alternative-insider-v2':'SEC Form 4',
         'alternative-multi-v2':'multi'}
LABELS={'materiality':'Obligation relative to annual revenue','incremental_obligation':'Positive obligation magnitude',
        'novelty':'Contract action recency','reaction':'Recent abnormal price move proxy','corroboration':'Distinct official positive catalyst',
        'purchase_significance':'Purchase significance','seniority':'Reporting owner role','cluster':'Distinct reporting-owner purchases',
        'fundamentals':'Reported financial condition','timing_reaction':'Filing lag and recent price reaction',
        'disclosure_freshness':'Disclosure recency','purchase_size':'Reported range lower bound',
        'transaction_recency':'Transaction-to-disclosure lag','filing_freshness':'Filing recency','material_item':'Filing item relevance'}
REQUIRED={'USAspending':{'materiality','incremental_obligation','novelty'},
          'SEC Form 4':{'purchase_significance','seniority','timing_reaction'},
          'Congressional disclosures':{'disclosure_freshness','purchase_size','transaction_recency'},
          'SEC 8-K':{'filing_freshness','material_item'}}


def finite(v):return type(v) in (int,float) and isfinite(v)
def days_since(day,value):
    try:
        delta=(day-date.fromisoformat(value)).days
        return delta if delta>=0 else None
    except (TypeError,ValueError):return None


def official(e):
    p=e.get('provenance') or {}
    if e.get('source')=='USAspending':
        return (p.get('provider')=='USAspending' and bool(p.get('award_id')) and
                p.get('modification') is not None and e.get('amount_kind')=='positive_transaction_obligation')
    if e.get('source') in ('SEC Form 4','SEC 8-K'):
        return p.get('provider')=='SEC EDGAR' and bool(p.get('accession')) and type(e.get('issuer_cik')) is int
    return False


def owner_ids(e):
    return {str(o['owner_cik']).lstrip('0') for o in e.get('reporting_owners',[])
            if isinstance(o,dict) and str(o.get('owner_cik','')).isdigit() and int(o['owner_cik'])>0}


def eligible_context(event,other,day,now,historical=False):
    if other.get('id')==event.get('id') or other.get('symbol')!=event.get('symbol') or other.get('revision_detected'):
        return False
    if event.get('issuer_cik') and other.get('issuer_cik') and event['issuer_cik']!=other['issuer_cik']:return False
    age=days_since(day,other.get('publication_date') or other.get('event_date'))
    if age is None or age>14:return False
    if historical:
        # Historical cluster evidence is restricted to earlier dated official
        # filings; a later archive retrieval is never a live observation.
        return other.get('source')=='SEC Form 4' and other.get('publication_date','')<str(day) and official(other)
    try:
        observed=datetime.fromisoformat(other['observed_at'])
        if observed>now or (now-observed).total_seconds()>14*86400:return False
    except (KeyError,ValueError,TypeError):return False
    return not other.get('research_only') and official(other)


def context(event,recent,day,now,historical=False):
    owners=owner_ids(event)
    additional=set();sources=set();ids=set();transactions=set()
    for other in recent:
        if not eligible_context(event,other,day,now,historical):continue
        source=other.get('source')
        # 8-K item metadata and provider congressional records cannot
        # corroborate a positive investment thesis.
        if source!=event.get('source') and source in ('USAspending','SEC Form 4'):
            if positive(other.get('amount')):
                sources.add(source);ids.add(other['id'])
        if source==event.get('source')=='SEC Form 4':
            others=owner_ids(other)
            if not owners or not others or not owners.isdisjoint(others):continue
            # Repeated duplicate reports from the same owner never increase
            # the cluster count. Different accessions alone are insufficient.
            signature=(tuple(sorted(others)),tuple(other.get('transaction_dates',[])),other.get('amount'))
            if signature in transactions:continue
            transactions.add(signature)
            additional.update(others);ids.add(other['id'])
    return {'distinct_other_owners':len(additional),'owner_ids':sorted(owners|additional),
            'corroborating_sources':sorted(sources),'supporting_event_ids':sorted(ids)[:30]}


def financials(event,day):
    result={}
    info=event.get('fundamentals') or {}
    for k,v in (info.get('facts') or {}).items():
        if not isinstance(v,dict) or not finite(v.get('value')):continue
        age=days_since(day,v.get('filed'));period=days_since(day,v.get('period_end'))
        if age is not None and period is not None and period<=550 and v['period_end']<=v['filed']:
            result[k]=v['value']
    return result


def assessment(event,day,now,recent=(),price_change=None,historical=False):
    source=event.get('source')
    weights=POLICIES.get(source)
    if not weights:return None
    if not isinstance(day,date) or now.tzinfo is None:raise ValueError('dated evidence required')
    parts=[]
    def add(k,v,note,proxy=False):
        parts.append({'key':k,'label':LABELS[k],'weight':weights[k],
                      'value':round(bounded(v),1) if finite(v) else None,'note':note,'proxy':proxy})
    amount=event.get('amount');publication=event.get('publication_date')
    age=days_since(day,publication or event.get('event_date'))
    facts=financials(event,day);ctx=context(event,recent,day,now,historical)
    market=event.get('market_context') or {}
    if market.get('asof')!=str(day):market={}
    move=price_change if finite(price_change) else None
    relative=market.get('relative_five_session_move')
    if finite(relative):move=relative
    reaction=100-1000*abs(move) if finite(move) else None
    cor=100 if ctx['corroborating_sources'] else None
    role=None;lag=None;ratio=None
    if source=='USAspending':
        revenue=facts.get('revenue')
        ratio=amount/revenue if positive(amount) and positive(revenue) else None
        add('materiality',100*min(1,ratio/.025) if finite(ratio) else None,
            f'Positive obligation equals {ratio:.2%} of filed annual revenue; not recognized revenue.' if finite(ratio) else 'Filed annual revenue or positive obligation unavailable.')
        inc=event.get('amount_kind')=='positive_transaction_obligation' and positive(amount)
        add('incremental_obligation',min(100,50+25*log10(amount/10_000_000)) if inc else None,
            'Verified positive transaction obligation, not total award value. Absolute dollars are a magnitude proxy.',True)
        add('novelty',max(0,70-3*age) if age is not None else None,
            'Action-date proxy only; actual public release date unknown.',True)
        add('reaction',reaction,'Five-session price move relative to SPY when available; not proof of pricing in.',True)
        add('corroboration',cor,'Distinct official positive catalyst observed within 14 days; unknown when none observed.')
    elif source=='SEC Form 4':
        add('purchase_significance',min(100,55+25*log10(amount/100_000)) if positive(amount) else None,
            'Reported direct code P dollars; not percentage of personal wealth. May include private purchases.',True)
        roles=event.get('reporting_owners',[])
        known=[o for o in roles if isinstance(o,dict) and str(o.get('owner_cik','')).isdigit() and int(o['owner_cik'])>0]
        if known:
            role=max(100 if o.get('officer') and any(t in str(o.get('officer_title','')).lower() for t in ('ceo','chief executive','cfo','chief financial')) else
                     85 if o.get('officer') else 70 if o.get('director') else 50 if o.get('ten_percent_owner') else 30 for o in known)
        add('seniority',role,'Fixed disclosed role rubric; no claim that executives possess undisclosed information.',True)
        add('cluster',min(100,70+10*ctx['distinct_other_owners']) if ctx['distinct_other_owners'] else None,
            'Distinct owner IDs in other verified filings; absence is unknown with incomplete coverage.')
        net=facts.get('net_income');cash=facts.get('operating_cash_flow');rev=facts.get('revenue')
        health=bounded(50+250*(net/rev)+150*(cash/rev)) if positive(rev) and finite(net) and finite(cash) else None
        add('fundamentals',health,'Filed annual net income and operating cash flow margins; coarse financial-condition proxy.',True)
        trade_dates=[days_since(day,d) for d in event.get('transaction_dates',[])]
        if age is not None and trade_dates and all(x is not None and x>=age for x in trade_dates):
            lag=max(trade_dates)-age
        timing=max(0,100-8*age-3*lag) if age is not None and lag is not None else None
        add('timing_reaction',(timing+bounded(reaction))/2 if finite(timing) and finite(reaction) else None,
            'Filing age and transaction-to-filing lag combined with price reaction; missing either leaves factor unknown.',True)
    elif source=='Congressional disclosures':
        lag=event.get('disclosure_lag_days')
        add('disclosure_freshness',max(0,100-8*age) if age is not None else None,'Provider disclosure date; not independently verified.')
        add('purchase_size',min(100,50+25*log10(amount/100_000)) if positive(amount) else None,'Lower bound of reported range, not exact amount.',True)
        add('corroboration',cor,'Other official positive event; does not verify this disclosure.')
        add('transaction_recency',max(0,100-2*lag) if finite(lag) and lag>=0 else None,'Trade-to-disclosure delay in calendar days.')
        add('reaction',reaction,'Recent price movement proxy.',True)
    else:
        add('filing_freshness',max(0,100-8*age) if age is not None else None,'Official filing date.')
        items=set(event.get('items',[]))
        add('material_item',80 if items&{'1.01','1.02','1.03','2.01','2.03','2.04','2.05','2.06','4.02','5.01'} else 50 if items else None,
            'Item category relevance, not positive direction or quantified economic effect.',True)
        add('corroboration',cor,'Separate positive official event, not verification of 8-K economics.')
        add('reaction',reaction,'Recent price movement proxy.',True)
    known={p['key']:p for p in parts if p['value'] is not None}
    coverage=sum(p['weight'] for p in known.values())
    score=round(sum(p['weight']*p['value'] for p in known.values())/coverage) if coverage else None
    proven=official(event)
    provenance=95 if proven else 35 if source=='Congressional disclosures' else 40
    if source=='USAspending':provenance=min(provenance,80) # publication timing is unknown
    if historical:provenance=min(provenance,80) # reconstructed availability, not observed
    confidence=round(.65*coverage+.35*provenance)
    # Risk is distinct from opportunity and evidence. Missing market risk is
    # explicitly unavailable; it cannot be filled with a neutral number.
    vol=market.get('annualized_volatility_20')
    risk_flags=[]
    if finite(vol) and vol>=0:
        risk=bounded(vol/.60*100)
        if finite(move):risk=max(risk,bounded(abs(move)*500))
        if source=='SEC 8-K' and set(event.get('items',[]))&{'1.03','2.04','3.01','4.02'}:risk=max(risk,90)
        risk=round(risk)
    else:risk=None;risk_flags.append('market_volatility_unavailable')
    if event.get('expanded_universe_eligible') is False:risk_flags.append('liquidity_unverified')
    if event.get('revision_detected'):risk_flags.append('revision_detected')
    blockers=[]
    if score is None:blockers.append('unscored')
    elif score<BUY:blockers.append('opportunity_below_threshold')
    if coverage<MIN_COVERAGE:blockers.append('insufficient_evidence_coverage')
    if not REQUIRED[source]<=known.keys():blockers.append('required_features_missing')
    if confidence<MIN_CONFIDENCE:blockers.append('confidence_below_threshold')
    if not proven:blockers.append('source_provenance_unverified')
    if age is None or age>14:blockers.append('event_date_missing_or_stale')
    if risk is None or risk>MAX_RISK:blockers.append('risk_unavailable_or_elevated')
    if event.get('research_only') or source in ('Congressional disclosures','SEC 8-K'):blockers.append('research_only_source_or_event')
    if event.get('revision_detected'):blockers.append('revision_detected')
    if event.get('expanded_universe_eligible') is False:blockers.append('liquidity_unverified')
    if not historical:
        try:
            observed=datetime.fromisoformat(event['observed_at'])
            if observed>now or (now-observed).total_seconds()>72*3600:raise ValueError('stale')
        except (ValueError,TypeError,KeyError):blockers.append('observation_missing_or_stale')
    status='candidate' if not blockers else 'unscored' if score is None else 'research_only' if 'research_only_source_or_event' in blockers else 'watch' if score>=WATCH else 'pass'
    thesis={'USAspending':'A financially material new government obligation may change expected future business activity.',
            'SEC Form 4':'A disclosed purchase by an insider may indicate conviction; repeated distinct owners strengthen the hypothesis.',
            'Congressional disclosures':'A reported purchase is an unverified research observation, not a trade recommendation.',
            'SEC 8-K':'A filing identifies a corporate development; direction and impact require independent analysis.'}[source]
    return {'version':VERSION,'source':source,'opportunity_score':score,'confidence_score':confidence,'risk_score':risk,
            'coverage':coverage,'status':status,'qualified':not blockers,'blockers':blockers,'risk_flags':risk_flags,
            'parts':parts,'context':ctx,'materiality_ratio':ratio,'disclosure_lag_days':lag,
            'source_provenance_score':provenance,'historical_reconstruction':historical,
            'thesis':thesis,'counterarguments':['Public information may already be priced in.','Heuristic scores are not validated probabilities.'],
            'thresholds':{'opportunity':BUY,'coverage':MIN_COVERAGE,'confidence':MIN_CONFIDENCE,'max_risk':MAX_RISK},
            'scored_on':str(day)}


def context_history(events,now,limit=1000):
    """Retain compact official context for 14 days, independent of UI truncation."""
    by_id={}
    for event in events:
        if not official(event) or event.get('research_only') or event.get('revision_detected'):continue
        try:
            observed=datetime.fromisoformat(event['observed_at'])
            if not 0<=(now-observed).total_seconds()<=14*86400:continue
            if not event.get('id'):continue
        except (ValueError,TypeError,KeyError):continue
        by_id.setdefault(event['id'],{k:event.get(k) for k in
            ('id','symbol','issuer_cik','source','amount','amount_kind','event_date','publication_date',
             'observed_at','provenance','transaction_dates','reporting_owners','research_only','revision_detected')
            if event.get(k) is not None})
    ordered=sorted(by_id.values(),key=lambda e:(e['observed_at'],e['id']),reverse=True)
    return ordered[:limit]


def rank_events(events):
    """Rank using only the new frozen model, independent of v1 allocation."""
    def key(e):
        a=e.get('source_assessment') or {}
        risk=a.get('risk_score')
        return (-(a.get('opportunity_score') or 0),-(a.get('confidence_score') or 0),
                risk if finite(risk) else 101,e['id'])
    return sorted(events,key=key)


def shadow_eligible(strategy_id,event,score):
    if not score or not score.get('qualified'):return False
    if strategy_id=='alternative-multi-v2':
        return bool(score['context']['corroborating_sources'])
    return event.get('source')==SHADOWS.get(strategy_id)


def policy_summary():
    return {'version':VERSION,'weights':POLICIES,'required_features':{s:sorted(v) for s,v in REQUIRED.items()},
            'thresholds':{'opportunity':BUY,'coverage':MIN_COVERAGE,'confidence':MIN_CONFIDENCE,'max_risk':MAX_RISK},
            'research_only':True,'validated_alpha':False,'primary_policy':'unchanged v1 control until promotion review'}

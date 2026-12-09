"""Frozen early-disclosure research model, not a trading or alpha claim.

All candidates and controls are studied prospectively on their own ledger of
observations. No order intents, changes to existing funds, or automatic promotion.
"""
from datetime import datetime,date,timedelta,timezone
from math import isfinite
from urllib.parse import urlparse
from zoneinfo import ZoneInfo
from copy import deepcopy
import json
import logging
import re
import time

from . import early_contracts as early, alternative_ingestion as ingest, forward_evidence as forward

log=logging.getLogger(__name__)
NY=ZoneInfo('America/New_York')
VERSION='contract-information-advantage-v1'
KEY='early-contracts:scoring:v1:latest'
JOURNAL='early-contracts:scoring:v1:session:'
NEWS_URL='https://api.gdeltproject.org/api/v2/doc/doc'
WEIGHTS={'novelty':30,'materiality':25,'reaction':20,'incremental_value':15,'reliability':10}
MAX_PER_SESSION=8
MAX_ENRICH=4
MAX_SEEN_GROUPS=10000
MAX_NEWS_RESULTS=50
MAX_NEWS_LOOKBACK=7
MAX_OBSERVATION_AGE_DAYS=30
MAX_DISCOVERY_MINUTES=90
MAX_DECISION_HOURS=24
MAX_REACTION=.02
BUY_RESEARCH=75
BAR_MINUTES=5

def policy():
    return {'version':VERSION,'weights':dict(WEIGHTS),'research_candidate_threshold':BUY_RESEARCH,
            'max_disclosure_to_discovery_minutes':MAX_DISCOVERY_MINUTES,'max_disclosure_to_decision_hours':MAX_DECISION_HOURS,
            'max_absolute_spy_adjusted_reaction':MAX_REACTION,'required_coverage':100,
            'first_public_disclosure_verified':False,'trade_eligible':False,'research_only':True,
            'note':'Frozen hypotheses. Bounded prior-reporting search cannot prove absence of prior knowledge. No portfolio or broker eligibility.'}

def finite(v):return type(v) in (int,float) and isfinite(v)
def positive(v):return finite(v) and v>0
def bounded(v):return max(0.,min(100.,v))
def dt(value):
    try:
        x=datetime.fromisoformat(value.replace('Z','+00:00'))
        return x.astimezone(timezone.utc) if x.tzinfo is not None and x.utcoffset() is not None else None
    except (AttributeError,TypeError,ValueError,OverflowError):return None

def group(row):
    if not isinstance(row,dict):return None
    number=early.contract_number(row.get('contract_number'))
    symbol=row.get('symbol')
    if not number or not isinstance(symbol,str) or not ingest.valid_ticker(symbol):return None
    mod=row.get('modification')
    if mod is not None and (not isinstance(mod,str) or not re.fullmatch(r'[A-Za-z0-9]{1,12}',mod)):return None
    return (symbol,number,mod.upper() if mod else None)

def group_id(row):
    g=group(row)
    return early.identity(*g) if g else None

def timing(row,now):
    pub=dt(row.get('publication_at'));seen=dt(row.get('observed_at'))
    valid=bool(pub and seen and pub<=seen<=now and row.get('publication_precision')=='provider_timestamp'
               and pub.astimezone(NY).date().isoformat()==row.get('publication_date'))
    return {'publication_at':pub.isoformat() if pub else None,
            'observed_at':seen.isoformat() if seen else None,'timestamp_valid':valid,
            'discovery_latency_minutes':(seen-pub).total_seconds()/60 if valid else None,
            'decision_latency_hours':(now-pub).total_seconds()/3600 if valid else None,
            'first_public_disclosure_verified':False}

def same_award(a,b):
    ga,gb=group(a),group(b)
    return bool(ga and gb and ga[:2]==gb[:2] and (ga[2] is None or gb[2] is None or ga[2]==gb[2]))

def prior_records(row,observations,transactions,now):
    """Exact ID and issuer only. Action dates never establish earlier publicity."""
    observed=dt(row.get('observed_at'));pub=dt(row.get('publication_at'))
    out=[];seen=set()
    for other in observations:
        if other.get('id')==row.get('id') or not same_award(row,other):continue
        first=dt(other.get('observed_at'));published=dt(other.get('publication_at'))
        if not first or first>now:continue
        earlier_seen=bool(observed and first<observed)
        earlier_pub=bool(pub and published and published<pub)
        od=other.get('publication_date');rd=row.get('publication_date')
        earlier_day=bool(isinstance(od,str) and isinstance(rd,str) and od<rd)
        if not (earlier_seen or earlier_pub or earlier_day):continue
        key=other.get('id')
        if key in seen:continue
        seen.add(key)
        out.append({'id':key,'source':other.get('source'),'url':other.get('url'),
                    'observed_at':other.get('observed_at'),'publication_at':other.get('publication_at'),
                    'publication_date':od,'modification':other.get('modification'),
                    'reason':'earlier_publication_or_observation','same_modification_verified':bool(group(row)[2] and group(row)[2]==group(other)[2])})
    for tx in transactions:
        p=tx.get('provenance') or {}
        first=dt(tx.get('observed_at'))
        other={'symbol':tx.get('symbol'),'contract_number':p.get('contract_number'),'modification':p.get('modification')}
        if tx.get('source')!='USAspending' or not same_award(row,other) or not first or not observed or first>=observed or first>now:continue
        key=tx.get('id')
        if key in seen:continue
        seen.add(key)
        out.append({'id':key,'source':'USAspending','url':tx.get('url'),'observed_at':tx.get('observed_at'),
                    'publication_at':None,'publication_date':None,'modification':p.get('modification'),
                    'reason':'obligation_record_already_observed','same_modification_verified':bool(group(row)[2] and group(row)[2]==group(other)[2])})
    return sorted(out,key=lambda x:(x.get('observed_at') or '',str(x.get('id'))))[:30]

def url_key(url):
    try:
        u=urlparse(url)
        if u.scheme not in ('http','https') or not u.hostname or u.username or u.password:return None
        host=u.hostname.lower()
        if host in ('www.war.gov','www.defense.gov','war.gov','defense.gov'):host='defense-official'
        return host,u.path.rstrip('/').lower()
    except (ValueError,TypeError):return None

def news_hits(payload,row,start,end):
    articles=payload.get('articles')
    if not isinstance(articles,list):raise ValueError('unrecognized news response')
    out=[];seen=set();unusable=0
    number=group(row)[1]
    for item in articles[:MAX_NEWS_RESULTS]:
        if not isinstance(item,dict):unusable+=1;continue
        try:stamp=datetime.strptime(item['seendate'],'%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
        except (KeyError,ValueError,TypeError):unusable+=1;continue
        key=url_key(item.get('url'))
        if stamp<start or stamp>end or key is None:unusable+=1;continue
        if key==url_key(row.get('url')) or key in seen:continue
        seen.add(key)
        # A provider search hit can be a false positive. Require the exact
        # identifier in visible title/URL for a stronger match; other hits
        # remain possible prior reporting and conservatively block candidates.
        title=str(item.get('title') or '')[:300]
        ids={early.contract_number(x) for x in early.CONTRACT_RE.findall(title+' '+str(item.get('url','')))}
        out.append({'url':str(item['url'])[:1200],'title':title,'provider_seen_at':stamp.isoformat(),
                    'exact_id_in_visible_metadata':number in ids,
                    'publication_at':None,'provider':'GDELT DOC'})
    return out,unusable,len(articles)>=MAX_NEWS_RESULTS

def news_check(row,now):
    pub=dt(row.get('publication_at'))
    g=group(row)
    if not pub or not g or not early.CONTRACT_RE.fullmatch(g[1]) or now<pub:
        return {'status':'unknown','hits':[],'note':'Precise publication time and supported exact PIID required.'}
    start=pub-timedelta(days=MAX_NEWS_LOOKBACK)
    number=g[1];hyphenated=number[:6]+'-'+number[6:8]+'-'+number[8]+'-'+number[9:]
    params={'query':'("'+number+'" OR "'+hyphenated+'")','mode':'ArtList','format':'json',
            'startdatetime':start.strftime('%Y%m%d%H%M%S'),'enddatetime':now.strftime('%Y%m%d%H%M%S'),
            'maxrecords':MAX_NEWS_RESULTS,'sort':'DateAsc'}
    try:
        raw,_=early.fetch(NEWS_URL,{'api.gdeltproject.org'},params=params)
        hits,unusable,truncated=news_hits(json.loads(raw),row,start,now)
        status='possible_prior_reporting' if hits else 'partial_unknown' if unusable or truncated else 'no_match_in_bounded_search'
        return {'status':status,'hits':hits[:12],'returned_hits':len(hits),'unusable':unusable,'truncated':truncated,
                'window_start':start.isoformat(),'window_end':now.isoformat(),
                'checked_at':now.isoformat(),'note':'GDELT seen time, not publisher timestamp. No match does not establish novelty or complete news coverage.'}
    except Exception as exc:
        return {'status':'unavailable','hits':[],'checked_at':now.isoformat(),**ingest.error(exc),
                'note':'News coverage unavailable; absence of prior reporting unknown.'}

def sessions(calendar):
    out=[]
    for r in calendar:
        d=date.fromisoformat(r['date'])
        def local(s):
            hh,mm=map(int,s[:5].split(':'))
            return datetime(d.year,d.month,d.day,hh,mm,tzinfo=NY).astimezone(timezone.utc)
        a,b=local(r['open']),local(r['close'])
        if a>=b:raise ValueError('invalid exchange interval')
        out.append((a,b))
    out.sort()
    if len(set(out))!=len(out):raise ValueError('duplicate exchange session')
    return out

def bars_for_reaction(payload,symbol,intervals,cutoff):
    if payload.get('next_page_token'):raise ValueError('incomplete reaction bars')
    result={}
    for ticker in (symbol,'SPY'):
        rows={}
        for bar in payload.get('bars',{}).get(ticker,[]):
            start=dt(bar.get('t'))
            if start is None or start.second or start.microsecond or start.minute%BAR_MINUTES:continue
            end=start+timedelta(minutes=BAR_MINUTES)
            if end>cutoff or not any(a<=start<end<=b for a,b in intervals):continue
            if end in rows:raise ValueError('duplicate intraday bar')
            if positive(bar.get('c')) and positive(bar.get('v')):rows[end]=bar['c']
        result[ticker]=rows
    return result

def reaction_from_bars(payload,symbol,publication,observed,cutoff,calendar):
    intervals=sessions(calendar)
    expected_pre=None;expected_post=None
    for a,b in intervals:
        if publication>=a+timedelta(minutes=BAR_MINUTES):
            expected_pre=max(expected_pre or a,min(b,publication))
        if cutoff>=b and b>publication:
            expected_post=max(expected_post or b,b)
    # No reaction can be measured from an announcement after the latest close.
    if not expected_pre or not expected_post or expected_post<=publication:
        return {'status':'unavailable','reason':'no_completed_regular_session_after_disclosure'}
    maps=bars_for_reaction(payload,symbol,intervals,cutoff)
    stock,spy=maps[symbol],maps['SPY']
    common=sorted(set(stock)&set(spy))
    before=[t for t in common if expected_pre-t<=timedelta(minutes=10) and t<=expected_pre and t<=publication]
    after=[t for t in common if expected_post-t<=timedelta(minutes=10) and t<=expected_post and t>=publication+timedelta(minutes=10)]
    if not before or not after:
        return {'status':'unavailable','reason':'missing_aligned_pre_disclosure_or_post_disclosure_bars'}
    a,b=before[-1],after[-1]
    def moves(end):
        own=stock[end]/stock[a]-1;bench=spy[end]/spy[a]-1
        return {'stock_return':own,'spy_return':bench,'excess_return':own-bench}
    at_seen=[t for t in common if publication+timedelta(minutes=5)<=t<=observed and observed-t<=timedelta(minutes=10)]
    return {'status':'measured','feed':'IEX adjusted five-minute regular-session bars',
            'pre_disclosure_bar_close':a.isoformat(),'post_disclosure_bar_close':b.isoformat(),
            'through_decision':moves(b),'through_discovery':moves(at_seen[-1]) if at_seen else None,
            'discovery_bar_close':at_seen[-1].isoformat() if at_seen else None,
            'note':'Stock return minus SPY, not beta-adjusted or proof of what the market knows.'}

def reaction(broker,row,now,calendar):
    t=timing(row,now)
    if not t['timestamp_valid']:return {'status':'unavailable','reason':'precise_timing_required'}
    pub=dt(t['publication_at']);seen=dt(t['observed_at'])
    if now-pub>timedelta(days=MAX_NEWS_LOOKBACK):
        return {'status':'unavailable','reason':'outside_bounded_price_window'}
    if row['symbol']=='SPY':return {'status':'unavailable','reason':'issuer_benchmark_collision'}
    try:
        intervals=sessions(calendar)
        earlier=[a for a,b in intervals if a<=pub]
        if not earlier:return {'status':'unavailable','reason':'prior_session_missing'}
        # Need prior close when publication is premarket, on a holiday, or
        # less than one complete five-minute bar after the open.
        start=min(earlier[-2:])
        payload=broker.get('/v2/stocks/bars',data=True,params={'symbols':row['symbol']+',SPY',
                  'timeframe':'5Min','start':start.isoformat(),'end':now.isoformat(),
                  'adjustment':'all','feed':'iex','limit':10000,'sort':'asc'})
        return reaction_from_bars(payload,row['symbol'],pub,seen,now,calendar)
    except Exception as exc:
        return {'status':'unavailable','reason':type(exc).__name__}

def revenue_at(facts,row,now):
    info=facts.get(row['symbol']) or {}
    if info.get('issuer_cik')!=row.get('issuer_cik'):return None
    f=(info.get('facts') or {}).get('revenue')
    if not isinstance(f,dict) or not positive(f.get('value')):return None
    try:
        filed=date.fromisoformat(f['filed']);period=date.fromisoformat(f['period_end'])
        day=now.astimezone(NY).date()
        # Filing dates alone cannot establish intraday availability.
        if not period<=filed<day or (day-period).days>550:return None
        return {'annual_revenue':f['value'],'filed':str(filed),'period_end':str(period),
                'accession':f.get('accession'),'url':info.get('url')}
    except (KeyError,TypeError,ValueError):return None

def score(row,now,prior,news,market,revenue):
    t=timing(row,now)
    pub=dt(t['publication_at'])
    known_prior=bool(prior or news.get('hits'))
    values={}
    # An empty search is only limited corroboration of a timely-disclosure
    # hypothesis. The novelty component is capped; never claim first release.
    latency=t['discovery_latency_minutes']
    if known_prior:values['novelty']=0.
    elif t['timestamp_valid'] and news.get('status')=='no_match_in_bounded_search':
        values['novelty']=bounded(80*(1-latency/360))
    else:values['novelty']=None
    rev=(revenue or {}).get('annual_revenue')
    amount=row.get('amount');inc=row.get('incremental_obligation')
    ratio=amount/rev if positive(amount) and positive(rev) else None
    inc_ratio=inc/rev if positive(inc) and positive(rev) and positive(amount) and inc<=amount else None
    ratio=ratio if finite(ratio) else None
    inc_ratio=inc_ratio if finite(inc_ratio) else None
    values['materiality']=bounded(100*ratio/.025) if finite(ratio) else None
    values['incremental_value']=bounded(100*inc_ratio/.01) if finite(inc_ratio) else None
    move=(market.get('through_decision') or {}).get('excess_return')
    values['reaction']=bounded(100-4000*abs(move)) if market.get('status')=='measured' and finite(move) else None
    source=row.get('source')
    provenance=row.get('provenance') or {}
    reliable=(source in (early.DOD,early.SAM) and provenance.get('provider')==source and
              provenance.get('mapping')=='exact reviewed issuer name' and type(row.get('issuer_cik')) is int and group(row))
    values['reliability']=0. if row.get('revision_detected') else (100. if source==early.DOD else 85.) if reliable else None
    coverage=sum(WEIGHTS[k] for k,v in values.items() if v is not None)
    total=sum(WEIGHTS[k]*v/100 for k,v in values.items() if v is not None) if coverage==100 else None
    blockers=[]
    if not reliable or row.get('revision_detected'):blockers.append('unverified_or_revised_source')
    if not t['timestamp_valid']:blockers.append('precise_publication_time_unknown')
    elif latency>MAX_DISCOVERY_MINUTES or t['decision_latency_hours']>MAX_DECISION_HOURS:blockers.append('disclosure_or_decision_too_old')
    if known_prior:blockers.append('prior_or_possible_wider_reporting')
    if news.get('status')!='no_match_in_bounded_search':blockers.append('bounded_news_check_not_clear')
    if not finite(move) or market.get('status')!='measured':blockers.append('price_reaction_unknown')
    elif abs(move)>MAX_REACTION:blockers.append('material_price_reaction')
    if coverage<100:blockers.append('incomplete_factor_coverage')
    if total is not None and total<BUY_RESEARCH:blockers.append('below_research_threshold')
    candidate=not blockers and total is not None and total>=BUY_RESEARCH
    return {'version':VERSION,'source':source,'scored_on':now.astimezone(NY).date().isoformat(),
            'opportunity_score':round(total,2) if total is not None else None,'coverage':coverage,
            'confidence_score':None,'risk_score':None,'qualified':False,'trade_eligible':False,
            'research_candidate':candidate,'status':'research_candidate' if candidate else 'unscored' if total is None else 'research_control',
            'blockers':blockers,'historical_reconstruction':False,'first_public_disclosure_verified':False,
            'parts':[{'key':k,'weight':WEIGHTS[k],'value':round(v,2) if v is not None else None} for k,v in values.items()],
            'timing':t,'prior_reports':prior,'news_check':news,'market_reaction':market,
            'financial_materiality':{'revenue_evidence':revenue,'announced_value_to_revenue':ratio,
                                     'explicit_obligation_to_revenue':inc_ratio},
            'limitations':'Research ranking only. No verified first public release, no complete news census, no established alpha.'}

def select_groups(queue,now,capacity=MAX_PER_SESSION):
    """Prioritize recent time-stamped disclosures, independent of score or amount.

    Reserve two slots for old/date-only controls when present; do not let the
    historical backlog consume the only slots with timely observations.
    """
    fresh=[];other=[]
    for pair in queue:
        t=timing(pair[1],now)
        (fresh if t['timestamp_valid'] and t['decision_latency_hours']<=MAX_DECISION_HOURS else other).append(pair)
    count=min(len(fresh),max(0,capacity-min(2,len(other))))
    selected=fresh[:count]+other[:capacity-count]
    used={g for g,_ in selected}
    selected.extend(p for p in fresh+other if p[0] not in used and len(selected)<capacity)
    return selected

def initial():
    return {'version':VERSION,'last_session':None,'seen':{},'latest_assessments':[],
            'forward':forward.initial(),'total_assessed':0,'total_research_candidates':0}

def run_step(store,broker,calendar,now,legacy,clock=lambda:datetime.now(timezone.utc)):
    local=now.astimezone(NY);day=local.date();session=str(day)
    if not any(b.astimezone(NY).date()==day and now>=b+timedelta(minutes=30) for _,b in sessions(calendar)):
        return {'status':'outside_close_window'}
    key='funds:early-score:v1:'+session
    store.state_once(KEY,initial())
    state=deepcopy(store.get_state(KEY))
    evidence_previous=state.get('last_session')
    if evidence_previous and evidence_previous>=session:return {'status':'already_saved'}
    if not store.claim_job(key):return {'status':'already_running_or_complete'}
    try:
        registry=store.get_state(early.KEY) or {}
        observations=registry.get('observations',[])
        scan=store.get_state(ingest.SCAN_KEY) or {}
        transactions=list(scan.get('events',[]))
        # The hourly scan buffer excludes consumed events; the primary ledger
        # retains recent prior observations. Read it without modifying it.
        family=store.get_state('simulation:family:v2:alternative') or {}
        transactions.extend(family.get('events',[]))
        # Persist each exact modification group once. Old or missing
        # timestamps are controls, not promoted to early opportunities.
        seen=state['seen'];pending={}
        for row in observations:
            g=group_id(row);first=dt(row.get('observed_at'))
            if row.get('source') not in (early.DOD,early.SAM) or not g or g in seen or not first or first>now or now-first>timedelta(days=MAX_OBSERVATION_AGE_DAYS):continue
            prev=pending.get(g)
            if prev is None or (row['observed_at'],row['id'])<(prev['observed_at'],prev['id']):pending[g]=row
        intervals=sessions(calendar)
        latest_close=max((b for _,b in intervals if b+timedelta(minutes=30)<=now),default=None)
        # A typical defense announcement is published after regular hours.
        # Do not irrevocably score it before a regular-session reaction can
        # exist. Defer to the next completed session, never backdate the score.
        waiting_for_session={g for g,r in pending.items() if (pub:=dt(r.get('publication_at'))) and latest_close and pub+timedelta(minutes=10)>latest_close}
        queue=sorted(((g,r) for g,r in pending.items() if g not in waiting_for_session),key=lambda p:(p[1]['observed_at'],p[1]['id']))
        remaining_capacity=max(0,MAX_SEEN_GROUPS-len(seen))
        selected=select_groups(queue,now,min(MAX_PER_SESSION,remaining_capacity))
        historical_observations=[v['observation'] for v in seen.values() if isinstance(v.get('observation'),dict)]
        # No price/news calls for imprecise or stale disclosures. Preserve their
        # denominator and freeze unknown assessments rather than dropping them.
        eligible=[g for g,r in selected if (t:=timing(r,now))['timestamp_valid'] and
                  t['decision_latency_hours']<=MAX_DECISION_HOURS and not r.get('revision_detected')][:MAX_ENRICH]
        facts={}
        if eligible:
            try:facts,_=ingest.fundamentals(store,[r for g,r in selected if g in eligible],legacy,now)
            except Exception:pass
        assessments=[];signals=[];news_paused=False
        for g,row in selected:
            prior=prior_records(row,[*observations,*historical_observations],transactions,now)
            news={'status':'unknown','hits':[],'note':'No completed bounded search.'}
            market={'status':'unavailable','reason':'outside_enrichment_budget_or_timing_gate'}
            if g in eligible:
                if not prior and not news_paused:
                    news=news_check(row,now)
                    if news.get('http_status') in (403,429):news_paused=True
                    time.sleep(.25)
                market=reaction(broker,row,now,calendar)
            result=score(row,now,prior,news,market,revenue_at(facts,row,now))
            assessments.append({'group_id':g,'observation':row,'assessment':result})
            # Separate, explicitly named research cohorts; reuse next-open
            # forward return accounting without joining existing learning.
            cohort={'research_candidate':'Early contract candidate','research_control':'Early contract control','unscored':'Early contract unscored'}[result['status']]
            signals.append({'signal_id':g,'symbol':row['symbol'],'source':cohort,
                            'observed_at':row['observed_at'],'research_only':True,'source_assessment':result})
            seen[g]={'observed_at':row['observed_at'],'decision_session':session,
                     'observation':{k:row.get(k) for k in ('id','source','symbol','contract_number','modification','observed_at','publication_at','publication_date','url')}}
        evidence=state['forward']
        delta=forward.resolve(evidence,broker,day,now)
        actual=max(now,clock())
        if actual.astimezone(NY).date()!=day:raise ValueError('session rolled over before commit')
        delta['admission']=forward.admit(evidence,signals,session,actual)
        state.update(last_session=session,latest_assessments=assessments,
                     total_assessed=state['total_assessed']+len(assessments),
                     total_research_candidates=state['total_research_candidates']+sum(x['assessment']['research_candidate'] for x in assessments),
                     queue_deferred=max(0,len(queue)-len(selected))+len(waiting_for_session),
                     waiting_for_regular_session=len(waiting_for_session),identity_capacity_exhausted=len(seen)>=MAX_SEEN_GROUPS,
                     updated_at=actual.isoformat())
        # Never forget an assessed award/modification to admit it as new.
        # At the explicit identity ceiling, stop new admissions, retain prior
        # observations and continue resolving outstanding research outcomes.
        snapshot={'version':VERSION,'session':session,'observed_at':actual.isoformat(),'feature_cutoff':now.isoformat(),
                  'policy':policy(),'assessments':assessments,'forward_evidence_delta':delta,
                  'queue_deferred':state['queue_deferred'],'waiting_for_regular_session':state['waiting_for_regular_session'],
                  'identity_capacity_exhausted':state['identity_capacity_exhausted'],'research_only':True}
        previous=store.get_state(KEY)['last_session']
        # Never permit a concurrent transition to overwrite another session.
        if previous!=evidence_previous:raise ValueError('concurrent score session')
        if not store.commit_contract_score_session(previous,state,snapshot):raise ValueError('score session commit conflict')
        result={'status':'completed','assessed':len(assessments),'research_candidates':sum(x['assessment']['research_candidate'] for x in assessments),'queue_deferred':state['queue_deferred']}
        store.complete_job(key,'completed',result)
        log.info('midas_contract_score status=completed assessed=%s candidates=%s deferred=%s waiting_session=%s',result['assessed'],result['research_candidates'],result['queue_deferred'],len(waiting_for_session))
        return result
    except Exception as exc:
        result={'status':'failed','error_type':type(exc).__name__}
        store.complete_job(key,'failed',result);return result

def presentation(store):
    state=store.get_state(KEY)
    if not state:return {'status':'not_collected','policy':policy(),'research_only':True}
    return {'status':'recorded','policy':policy(),'last_session':state.get('last_session'),
            'updated_at':state.get('updated_at'),'total_assessed':state['total_assessed'],
            'total_research_candidates':state['total_research_candidates'],'queue_deferred':state.get('queue_deferred',0),'waiting_for_regular_session':state.get('waiting_for_regular_session',0),
            'identity_capacity_exhausted':state.get('identity_capacity_exhausted',False),
            'latest_assessments':state['latest_assessments'],'forward_evidence':forward.summary(state['forward']),
            'research_only':True,'trade_eligible':False}

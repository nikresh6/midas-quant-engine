"""Separate forward-only experimental funds. No broker orders or real money.
Persist actual observations and simulated fills in TiDB; no retrospective signals.
"""
from datetime import date, datetime, timedelta, timezone
from math import isfinite
from copy import deepcopy
from . import simulation as sim
from urllib.parse import quote
from zoneinfo import ZoneInfo
import os
import json
from hashlib import sha256
import logging
import re
import requests
import xml.etree.ElementTree as ET

KEY='experimental-funds:latest:v1'
CAPITAL=10000.0
COST=.001
ETFS=('SPY','QQQ','IWM','TLT','GLD')
COMPANIES={
 'LMT':('LOCKHEED MARTIN CORPORATION',936468),
 'NOC':('NORTHROP GRUMMAN CORPORATION',1133421),
 'GD':('GENERAL DYNAMICS CORPORATION',40533),
 'RTX':('RTX CORPORATION',101829),
 'BA':('THE BOEING COMPANY',12927),
 'LHX':('L3HARRIS TECHNOLOGIES INC',202058),
 'LDOS':('LEIDOS INC',1336920),
 'HII':('HUNTINGTON INGALLS INDUSTRIES INC',1501585),
 'PLTR':('PALANTIR TECHNOLOGIES INC',1321655),
 'ACN':('ACCENTURE PLC',1467373),
 'IBM':('INTERNATIONAL BUSINESS MACHINES CORPORATION',51143),
 'MSFT':('MICROSOFT CORPORATION',789019),
 'ORCL':('ORACLE CORPORATION',1341439),
 'HON':('HONEYWELL INTERNATIONAL INC',773840),
 'CAT':('CATERPILLAR INC',18230),
 'DE':('DEERE & COMPANY',315189),
 'GE':('GENERAL ELECTRIC COMPANY',40545),
 'TXT':('TEXTRON INC',217346),
 'BAH':('BOOZ ALLEN HAMILTON HOLDING CORPORATION',1443646),
 'CACI':('CACI INTERNATIONAL INC',16058),
 'SAIC':('SCIENCE APPLICATIONS INTERNATIONAL CORPORATION',1571123),
 'KBR':('KBR INC',1357615),
 'J':('JACOBS SOLUTIONS INC',52988),
 'OSK':('OSHKOSH CORPORATION',775158),
 'MCK':('MCKESSON CORPORATION',927653),
 'CVS':('CVS HEALTH CORPORATION',64803),
 'PFE':('PFIZER INC',78003),
 'MRK':('MERCK & CO INC',310158),
 'FDX':('FEDEX CORPORATION',1048911),
 'UPS':('UNITED PARCEL SERVICE INC',1090727),
}
NY=ZoneInfo('America/New_York')
log=logging.getLogger(__name__)

def initialize(store):
    existing=store.get_state(KEY)
    if existing is not None:return existing
    initial={'alternative':empty(),'quant':empty(),'events':[],'sources':{},
             'created_at':datetime.now(timezone.utc).isoformat(),'mode':'FORWARD_SIMULATION'}
    store.state_once(KEY,initial)
    return store.get_state(KEY)


def normal(s):
    return re.sub(r'[^A-Z0-9]','',str(s).upper())

def money(x):
    try:
        v=float(x)
        return v if isfinite(v) and v>0 else 0.
    except (ValueError,TypeError):
        return 0.

empty=sim.empty

def parse_form4(content,symbol):
    root=ET.fromstring(content)
    if root.findtext('./issuer/issuerTradingSymbol','').upper()!=symbol:return 0.
    total=0.
    for tx in root.findall('./nonDerivativeTable/nonDerivativeTransaction'):
        if (tx.findtext('./transactionCoding/transactionCode')=='P' and
            tx.findtext('./transactionAmounts/transactionAcquiredDisposedCode/value')=='A' and
            tx.findtext('./ownershipNature/directOrIndirectOwnership/value')=='D' and
            tx.findtext('./transactionCoding/equitySwapInvolved','0') not in ('1','true')):
            total+=money(tx.findtext('./transactionAmounts/transactionShares/value'))*money(tx.findtext('./transactionAmounts/transactionPricePerShare/value'))
    return total

SCAN_KEY='experimental-funds:discovery:v2'

def congressional(now):
    from .alternative_ingestion import congressional as fetch
    return fetch(now)


def collect_sources(now,seen,store=None):
    from .alternative_ingestion import collect
    from .storage import Storage
    return collect(store or Storage(),now,seen,COMPANIES)

def discovery(store,now):
    # Separate key: weekend/manual scans never change fund positions or overwrite a close ledger.
    key='funds:discovery:'+now.astimezone(NY).strftime('%Y%m%d:%H')
    if not store.claim_job(key):return {'status':'already_running_or_complete'}
    try:
        state=read_funds(store) or initialize(store)
        events,sources=collect_sources(now,set(state['alternative']['seen']),store)
        store.set_state(SCAN_KEY,{'events':events[:200],'sources':sources,'checked_at':now.isoformat()})
        store.complete_job(key,'completed',{'count':len(events),'sources':sources})
        log.info('midas_funds discovery count=%s sources=%s',len(events),{k:v['status'] for k,v in sources.items()})
        return {'status':'discovery_completed','count':len(events)}
    except Exception as exc:
        store.complete_job(key,'failed',{'error_type':type(exc).__name__})
        log.exception('midas_funds discovery failed')
        return {'status':'failed'}


OVERNIGHT='experimental-funds:overnight:v1'

def preopen_window(calendar,now):
    """(session just closed, today) from 6:00 until the open on a trading day, else None."""
    local=now.astimezone(NY);today=local.date().isoformat()
    row=next((r for r in calendar if r['date']==today),None)
    previous=max((r['date'] for r in calendar if r['date']<today),default=None)
    if not row or not previous:return None
    hour,minute=map(int,row['open'][:5].split(':'))
    return (previous,today) if 360<=local.hour*60+local.minute<hour*60+minute else None

def overnight(store,broker,calendar,now):
    """Collect what became public since the last close, with the same context the close uses.

    Changes no fund. The close job still reads every one of these events itself.
    """
    window=preopen_window(calendar,now)
    if not window:return {'status':'outside_window'}
    session,today=window
    found=discovery(store,now)
    local=now.astimezone(NY)
    if local.hour*60+local.minute<540:return found
    saved=store.get_state(OVERNIGHT) or {}
    if saved.get('session')==session and saved.get('today')==today:return {'status':'already_saved'}
    state=read_funds(store) or {}
    alt=state.get('alternative') or {}
    if alt.get('last_session')!=session:return {'status':'waiting_for_close'}
    key='funds:overnight:'+today+f':{local.hour}'
    if not store.claim_job(key):return {'status':'already_running_or_complete'}
    try:
        from .alternative_ingestion import MAX_CLOSE_EVENTS,fundamentals
        from . import alternative_alpha as alpha
        from .event_scoring import recent_moves
        scan=store.get_state(SCAN_KEY) or {}
        seen=set(alt.get('seen') or [])
        events=[deepcopy(e) for e in scan.get('events') or [] if e.get('id') and e['id'] not in seen]
        events.sort(key=lambda e:(e.get('observed_at',''),e['id']),reverse=True)
        events=events[:MAX_CLOSE_EVENTS]
        day=date.fromisoformat(session)
        context={};symbols={e['symbol'] for e in events}|{'SPY'}
        moves=recent_moves(broker,symbols,day,now,context)
        for symbol,c in context.items():
            if symbol in moves and 'SPY' in moves:c['relative_five_session_move']=moves[symbol]-moves['SPY']
        facts,_=fundamentals(store,[e for e in events if not e.get('research_only')],COMPANIES,now)
        history=alpha.context_history([*events,*(state.get('events') or [])],now)
        signals=[]
        for e in events:
            c=context.get(e['symbol'])
            e['market_context']=c
            if e['symbol'] not in COMPANIES and not e.get('research_only'):e['expanded_universe_eligible']=bool(c and c.get('liquidity_proxy_passed'))
            signals.append({'signal_id':e['id'],**{k:e.get(k) for k in ('symbol','source','observed_at','event_date','title','url','amount','amount_kind','publication_date',
                'transaction_dates','reporting_owners','items','market_context','expanded_universe_eligible','revision_detected')},
                'fundamentals':facts.get(e['symbol']),'source_assessment':alpha.assessment(e,day,now,history,moves.get(e['symbol'])),'research_only':bool(e.get('research_only'))})
        store.set_state(OVERNIGHT,{'session':session,'today':today,'recorded_at':now.isoformat(),'signals':signals,'scan_checked_at':scan.get('checked_at')})
        store.complete_job(key,'completed',{'count':len(signals)})
        return {'status':'completed','count':len(signals)}
    except Exception as exc:
        store.complete_job(key,'failed',{'error_type':type(exc).__name__})
        log.exception('midas_funds overnight failed')
        return {'status':'failed','error_type':type(exc).__name__}


def prices(broker, symbols, day, now):
    if not symbols:return {}
    # Unadjusted prices for simulated fills; corporate actions not yet modeled.
    result=broker.get('/v2/stocks/bars',data=True,params={'symbols':','.join(sorted(symbols)),
        'timeframe':'1Day','start':day+'T00:00:00'+('-04:00' if now.astimezone(NY).dst() else '-05:00'),'end':now.isoformat(),
        'adjustment':'raw','feed':'iex','limit':1000})
    if result.get('next_page_token'):raise ValueError('Unexpected incomplete bars')
    out={}
    for symbol,rows in result.get('bars',{}).items():
        for bar in rows:
            if str(bar.get('t',''))[:10]==day and money(bar.get('o')) and money(bar.get('c')):
                out[symbol]={'open':float(bar['o']),'close':float(bar['c'])}
    return out

def etf_decision(store, symbol, session, now):
    """Read a contemporaneously persisted model decision, not a retrospective report."""
    report = store.get_state('analog-latest:'+symbol) or {}
    latest = report.get('latest') or {}
    model = report.get('model_id')
    if report.get('status') == 'EVALUATION_BLOCKED':
        return None, 'evaluation_blocked'
    if not isinstance(model, str) or not model:
        return None, 'model_missing'
    if latest.get('date') != session:
        return None, 'stale_or_missing_session'
    saved = store.get_state(f'analog-decision:{model}:{symbol}:{session}') or {}
    try:
        created = datetime.fromisoformat(saved['created_at'])
        local = created.astimezone(NY)
        valid = (created.tzinfo is not None and created.utcoffset() is not None
                 and created <= now and str(local.date()) == session
                 and (local.hour, local.minute) >= (16, 30))
    except (KeyError, ValueError, TypeError):
        valid = False
    signal = saved.get('signal')
    if (not valid or saved.get('model_id') != model or saved.get('date') != session
            or type(signal) not in (int, float) or signal not in (0., 1.)):
        return None, 'no_verified_forward_decision'
    if latest.get('signal') != signal:
        return None, 'report_decision_mismatch'
    return saved, 'signal_buy' if signal == 1 else 'signal_cash'


def daily_fund_readiness(store, now):
    """Avoid consuming the daily fund lease while the ETF research is still running."""
    from .pipeline import daily_job_key
    local = now.astimezone(NY)
    key = daily_job_key(local.strftime('%Y%m%d'))
    job = store.job_status(key)
    if not job:
        return 'daily_research_not_started'
    if job['status'] == 'completed':
        return 'ready'
    if job['status'] == 'failed' and job['attempts'] >= 3:
        return 'daily_research_exhausted'
    return 'daily_research_pending'


advance=sim.advance
FAMILY_KEYS={family:'simulation:family:v2:'+family for family in ('alternative','quant')}


def initialize_family(store,family):
    key=FAMILY_KEYS[family]
    existing=store.get_state(key)
    if existing is not None:return existing
    legacy=initialize(store)
    primary=deepcopy(legacy[family])
    primary['strategy_id']=sim.PRIMARY[family]
    shadows={key:{**empty(),'strategy_id':key} for key in sim.SHADOWS[family]}
    benchmark={**empty(),'strategy_id':sim.BENCHMARK[family]}
    state={'family':family,'schema':sim.SCHEMA,'last_session':primary['last_session'],
           'primary':primary,'shadows':shadows,'benchmark':benchmark,
           'created_at':legacy.get('created_at'),'updated_at':legacy.get('updated_at'),
           'decision_audit':(legacy.get('decision_audit') or {}).get('alternative' if family=='alternative' else 'etf',[]),
           'signals':[],'comparisons':{}}
    if family=='alternative':
        state.update({k:deepcopy(legacy[k]) for k in ('events','sources','learning_state','learning','scoring_version') if k in legacy})
    store.state_once(key,state)
    return store.get_state(key)


OPEN_KEY='simulation:open:v1:quant:'
def primary_digest(ledger):
    return sha256(json.dumps(ledger,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def recorded_open(store,state,session):
    journal=store.get_state(OPEN_KEY+session)
    if journal and journal.get('session')==session and journal.get('previous_session')==state.get('last_session') and journal.get('base_digest')==primary_digest(state['primary']):
        return journal
    return None

def outstanding_open(store,state,through_session):
    # One outstanding opening can exist per completed primary close. Retain
    # it even when the close job missed a session; never discard recorded fills.
    direct=recorded_open(store,state,through_session)
    if direct:return direct
    if not state.get('last_session') or not hasattr(store,'state_prefix'):return None
    for j in store.state_prefix(OPEN_KEY,limit=8):
        if state['last_session']<j.get('session','')<=through_session and j.get('previous_session')==state['last_session'] and j.get('base_digest')==primary_digest(state['primary']):
            return j
    return None

def record_quant_open(store,broker,now,calendar):
    """Fast scheduled opening transition, independent of expensive research."""
    local=now.astimezone(NY);session=local.date().isoformat()
    row=next((r for r in calendar if r['date']==session),None)
    previous=max((r['date'] for r in calendar if r['date']<session),default=None)
    if not row or not previous:return {'status':'not_session'}
    oh,om=map(int,row['open'][:5].split(':'));ch,cm=map(int,row['close'][:5].split(':'))
    minute=local.hour*60+local.minute
    if not oh*60+om+5<=minute<ch*60+cm-30:return {'status':'outside_open_window'}
    state=store.get_state(FAMILY_KEYS['quant'])
    if not state or state.get('last_session')!=previous:return {'status':'no_previous_close'}
    if recorded_open(store,state,session):return {'status':'already_saved'}
    ledger=state['primary']
    pending={s for s,p in ledger['pending'].items() if p.get('session')==previous}
    if not pending:return {'status':'no_pending'}
    symbols=set(ledger['positions'])|pending
    marks=prices(broker,symbols,session,now)
    if not symbols<=sim.valid_marks(marks).keys():return {'status':'awaiting_open_prices'}
    opening_marks={s:{'open':marks[s]['open'],'close':marks[s]['open']} for s in symbols}
    opened=sim.opening_ledger(ledger,session,opening_marks,now,previous)
    journal={'session':session,'previous_session':previous,'base_digest':primary_digest(ledger),
             'observed_at':now.isoformat(),'marks':opening_marks,'ledger':opened}
    if not store.commit_quant_open(previous,journal):return {'status':'already_saved_or_close_changed'}
    fills=sum(t['session']==session for t in opened['trades'])
    logging.getLogger('uvicorn.error').info('midas_etf_open session=%s fills=%s pending=%s',session,fills,len(opened['pending']))
    return {'status':'completed','session':session,'fills':fills}

def read_funds(store):
    """Compatibility projection. Read-only and safe inside API read_snapshot."""
    legacy=store.get_state(KEY)
    families={name:store.get_state(key) for name,key in FAMILY_KEYS.items()}
    if legacy is None and not any(families.values()):return None
    result=deepcopy(legacy or {})
    result['research_registry']=deepcopy(sim.REGISTRY)
    result['shadow_portfolios']={}
    result['benchmarks']={}
    result['family_updates']={}
    result['decision_audit']=deepcopy(result.get('decision_audit') or {})
    result['signal_registry']={}
    result['comparisons']={}
    result['research_governance']={}
    result['portfolio_risk']={}
    from . import portfolio_risk as risk
    result['risk_policies']={key:risk.policy(key) for key in risk.RULES}
    for family,state in families.items():
        if state is None:continue
        result[family]=state['primary']
        if family=='quant':
            today=datetime.now(timezone.utc).astimezone(NY).date().isoformat()
            journal=outstanding_open(store,state,today)
            if journal and state['last_session']<journal['session']:
                result[family]=journal['ledger']
                result['quant_opening']={'session':journal['session'],'observed_at':journal['observed_at'],'valuation_basis':'observed_session_open','close_pending':True}
        result['family_updates'][family]={'session':state['last_session'],'updated_at':state.get('updated_at')}
        result['decision_audit']['alternative' if family=='alternative' else 'etf']=state['decision_audit']
        result['signal_registry'][family]={'session':state['last_session'],'signals':state['signals']}
        result['shadow_portfolios'].update(state['shadows'])
        result['benchmarks'][sim.BENCHMARK[family]]=state['benchmark']
        result['comparisons'].update(state['comparisons'])
        if 'research_governance' in state:result['research_governance'][family]=state['research_governance']
        result['portfolio_risk'].update(state.get('portfolio_risk',{}))
        if family=='alternative':
            for k in ('events','sources','learning_state','learning','scoring_version','ingestion_queue','source_model_policy','forward_evidence'):
                if k in state:result[k]=state[k]
            # Preserve the existing frontend's alternative source freshness meaning.
            result['updated_at']=state.get('updated_at')
    return result


def alternative_decisions(state,store,broker,now,day,session):
    alt=state['primary']
    events,sources=collect_sources(now,set(alt['seen']),store)
    for symbol,pos in alt['positions'].items():
        if (day-type(day).fromisoformat(pos['entry_session'])).days>=28:
            alt['pending'][symbol]={'side':'sell','session':session,'reason':{'title':'Sold after the 28-day holding period','source':'Fund policy'}}
    from . import portfolio_risk as risk
    for key,shadow in state['shadows'].items():
        if key==risk.ALT:continue
        for symbol,pos in shadow['positions'].items():
            if (day-type(day).fromisoformat(pos['entry_session'])).days>=28:
                shadow['pending'][symbol]={'side':'sell','session':session,'reason':{'title':'Fixed 28-day holding period','source':'Research policy'}}
    state['risk_exits']=risk.exits(state['shadows'][risk.ALT],session)
    from .event_scoring import score_event,revenue_from_facts,recent_moves,VERSION
    from . import event_learning as learning
    learned=state.get('learning_state') or learning.initial()
    try:
        learning.resolve(learned,broker,day,now)
        learning.evaluate(learned,session)
    except Exception:
        log.exception('midas_funds learning data unavailable')
    seen=set(alt['seen'])
    new=[]
    from .alternative_ingestion import MAX_CLOSE_EVENTS
    queue=sorted((e for e in events if e['id'] not in seen),key=lambda e:(e.get('observed_at',''),e['id']))
    unseen=queue[:MAX_CLOSE_EVENTS]
    state['ingestion_queue']={'unprocessed_at_start':len(queue),'decision_budget':MAX_CLOSE_EVENTS,'deferred':max(0,len(queue)-len(unseen))}
    # Previously observed source events are never assigned a new first-seen time.
    # Keep delayed/cached discoveries in research but do not trade stale observations.
    for e in unseen:
        try:
            first=datetime.fromisoformat(e['observed_at'])
            if first>now or (now-first).total_seconds()>72*3600:e['research_only']=True
        except (ValueError,TypeError,KeyError):e['research_only']=True
    symbols_to_score={e['symbol'] for e in unseen if not e.get('research_only')}
    # Market context for research-only sources is bounded as well; no order
    # eligibility is granted by scoring an otherwise excluded disclosure.
    research_symbols=sorted({e['symbol'] for e in unseen if e.get('research_only')}-symbols_to_score)[:25]
    moves={};market_context={}
    try:
        moves=recent_moves(broker,symbols_to_score|set(research_symbols)|{'SPY'},day,now,market_context)
        if 'SPY' in moves:
            for symbol,context in market_context.items():
                if symbol in moves:context['relative_five_session_move']=moves[symbol]-moves['SPY']
    except Exception:
        log.warning('midas_funds score price data unavailable')
    from .alternative_ingestion import fundamentals
    company_facts,facts_info=fundamentals(store,[e for e in unseen if not e.get('research_only')],COMPANIES,now)
    sources['SEC company facts']=facts_info
    revenues={}
    for event in unseen:
        context=market_context.get(event['symbol'])
        if context:event['market_context']=context
        if event['symbol'] not in COMPANIES and not event.get('research_only'):
            event['expanded_universe_eligible']=bool(context and context.get('liquidity_proxy_passed'))
        info=company_facts.get(event['symbol'])
        if info:
            event['fundamentals']=info
            revenue=info['facts'].get('revenue')
            if revenue:revenues[event['symbol']]=revenue['value']
    # Corroboration must come from a distinct source actually observed within 14 days.
    # A zero result from partial/disabled source coverage is not negative evidence.
    all_recent=events+state.get('events',[])
    confirmation_checked=all(sources.get(k,{}).get('status')=='ok' for k in ('USAspending','SEC Form 4','Congressional disclosures'))
    for event in unseen:
        independent=set()
        for other in all_recent:
            if other.get('research_only') or other.get('symbol')!=event['symbol'] or other.get('source')==event['source']:continue
            try:
                age=(now-datetime.fromisoformat(other['observed_at'])).total_seconds()
                if 0<=age<=14*86400:independent.add(other['source'])
            except (ValueError,TypeError,KeyError):continue
        if event.get('research_only'):continue
        event['assessment']=score_event(event,day,revenues.get(event['symbol']),independent,
                                        moves.get(event['symbol']),confirmation_checked,learned['weights'],learned['version'])
    from . import alternative_alpha as alpha
    source_context=alpha.context_history([*events,*state.get('source_context',[]),*state.get('events',[])],now)
    for event in unseen:
        event['source_assessment']=alpha.assessment(event,day,now,source_context,moves.get(event['symbol']))
    state['source_context']=source_context
    state['source_model_policy']=alpha.policy_summary()
    alternative_audit=[]
    registry=[]
    for event in sorted(unseen,key=lambda x:(-((x.get('assessment') or {}).get('score') or 0),-x['amount'],x['id'])):
        if event['id'] in seen:continue
        seen.add(event['id']);new.append(event)
        symbol=event['symbol']
        assessment=event.get('assessment') or {}
        if event.get('research_only'): why='research_only'
        elif event.get('expanded_universe_eligible') is False: why='expanded_universe_liquidity_unverified'
        elif assessment.get('decision')!='buy': why='score_or_evidence_gate'
        elif not alt.get('valuation_complete'): why='incomplete_valuation'
        elif symbol in alt['positions']: why='already_held'
        elif symbol in alt['pending']: why='already_pending'
        elif len(alt['positions'])+sum(x['side']=='buy' for x in alt['pending'].values())>=10: why='position_limit'
        else:
            why='buy_planned'
            alt['pending'][symbol]={'side':'buy','session':session,'budget':min(CAPITAL,alt['equity'])*.05,'reason':event}
        alternative_audit.append({'event_id':event['id'],'symbol':symbol,'result':why,
                                  'score':assessment.get('score'),'coverage':assessment.get('coverage'),
                                  'source_assessment':{k:(event.get('source_assessment') or {}).get(k) for k in ('opportunity_score','confidence_score','risk_score','status')}})
        entry={'signal_id':event['id'],'symbol':symbol,'source':event['source'],
               'observed_at':event.get('observed_at'),'event_date':event.get('event_date'),
               'title':event.get('title'),'url':event.get('url'),'amount':event.get('amount'),
               'amount_kind':event.get('amount_kind'),'caveat':event.get('caveat'),
               'provenance':event.get('provenance'),'publication_date':event.get('publication_date'),
               'transaction_dates':event.get('transaction_dates'),'fundamentals':event.get('fundamentals'),
               'reporting_owners':event.get('reporting_owners'),'items':event.get('items'),
               'market_context':event.get('market_context'),'expanded_universe_eligible':event.get('expanded_universe_eligible'),
               'assessment':assessment or None,'source_assessment':event.get('source_assessment'),'research_only':bool(event.get('research_only')),
               'decisions':{'alternative-primary':why}}
        score,coverage=sim.fixed_event_score(assessment)
        entry.update(fixed_score=score,fixed_coverage=coverage)
        for key,shadow in state['shadows'].items():
            if key in alpha.SHADOWS or key==risk.ALT:continue
            if event.get('research_only'):decision='research_only'
            elif event.get('expanded_universe_eligible') is False:decision='expanded_universe_liquidity_unverified'
            elif score is None or score<sim.REGISTRY[key]['threshold']:decision='score_or_evidence_gate'
            else:decision=sim.plan_buy(shadow,symbol,session,event,.05,10)
            entry['decisions'][key]=decision
        registry.append(entry)
    # v2 challengers compete for their own capacity using their own scores.
    entries={r['signal_id']:r for r in registry}
    for event in alpha.rank_events(new):
        for key in alpha.SHADOWS:
            shadow=state['shadows'][key]
            if event.get('research_only'):decision='research_only'
            elif event.get('expanded_universe_eligible') is False:decision='expanded_universe_liquidity_unverified'
            elif not alpha.shadow_eligible(key,event,event.get('source_assessment')):decision='source_specific_gate'
            else:decision=sim.plan_buy(shadow,event['symbol'],session,{**event,'strategy_policy':alpha.VERSION},.05,10)
            entries[event['id']]['decisions'][key]=decision
    for event in alpha.rank_events(new):
        if event.get('research_only'):decision='research_only'
        elif event.get('expanded_universe_eligible') is False:decision='expanded_universe_liquidity_unverified'
        elif not (event.get('source_assessment') or {}).get('qualified'):decision='source_specific_gate'
        else:decision=risk.plan(state['shadows'][risk.ALT],event['symbol'],session,{**event,'strategy_policy':alpha.VERSION},event.get('market_context'))
        entries[event['id']]['decisions'][risk.ALT]=decision
    learning.track(learned,unseen,session)
    state['learning_state']=learned
    state['learning']=learning.summary(learned)
    alt['seen']=sorted(seen)
    state['events']=(new+state['events'])[:200]
    state['scoring_version']=VERSION
    state['sources']=sources
    state['decision_audit']=alternative_audit
    state['signals']=registry


def etf_decisions(state,store,now,session,market_context=None):
    quant=state['primary']
    etf_audit=[]
    registry=[]
    for symbol in ETFS:
        latest,why=etf_decision(store,symbol,session,now)
        audit={'symbol':symbol,'result':why}
        etf_audit.append(audit)
        if latest is None:
            registry.append({'signal_id':f'matching:{symbol}:{session}','symbol':symbol,'source':'matching','decision':why})
            continue
        signal=latest['signal']
        model=latest['model_id']
        from .matching import explain_decision
        evidence=explain_decision(latest)
        audit.update(model_id=model,signal=signal,observed_at=latest.get('created_at'),math_evidence=evidence)
        reason={'title':f'{symbol}: {"buy" if signal==1 else "cash"} | '+evidence['summary'],'source':'MiDAS quantitative research',
                'detail':evidence['summary'],'model_id':model,'signal':signal,'math_evidence':evidence,'event_date':session,'observed_at':latest.get('created_at'),
                'caveat':'Research model may not qualify for Alpaca execution; separate forward simulation.'}
        if signal==1 and symbol not in quant['positions'] and quant.get('valuation_complete'):
            audit['result']='buy_planned'
            quant['pending'][symbol]={'side':'buy','session':session,'budget':min(CAPITAL,quant['equity'])*.2,'reason':reason}
        elif signal==0 and symbol in quant['positions']:
            audit['result']='sell_planned'
            quant['pending'][symbol]={'side':'sell','session':session,'reason':reason}
        elif signal==1 and not quant.get('valuation_complete'):
            audit['result']='incomplete_valuation'
        elif signal==1:
            audit['result']='already_held'
        else:
            audit['result']='cash_signal'
    shadow=state['shadows']['etf-trend-20-80-v1']
    for audit in etf_audit:
        if 'model_id' in audit:
            registry.append({'signal_id':f"matching:{audit['model_id']}:{audit['symbol']}:{session}",
                             'symbol':audit['symbol'],'source':'matching','model_id':audit['model_id'],
                             'signal':audit['signal'],'observed_at':audit.get('observed_at'),'decision':audit['result'],'math_evidence':audit.get('math_evidence')})
    for symbol in ETFS:
        row=store.fixed_trend_decision(symbol,session,now)
        entry={'signal_id':f'trend:20:80:{symbol}:{session}','symbol':symbol,'source':'fixed_trend',
               'strategy_id':'etf-trend-20-80-v1','decision':'no_verified_forward_decision'}
        if row is not None:
            entry.update(signal=row['signal'],observed_at=row['observed_at'],bar_time=row.get('bar_time'),
                         decision=sim.plan_binary(shadow,symbol,session,
                             {'title':f'Fixed trend 20/80: {symbol}','source':'Immutable strategy shadow',
                              'model_id':'trend:20:80','observed_at':row['observed_at']},row['signal']))
        registry.append(entry)
    from .etf_ensemble import read_decision
    for symbol in ETFS:
        row=read_decision(store,symbol,session,now)
        for policy in ('majority','regime'):
            strategy_id=f'etf-ensemble-{policy}-v1'
            entry={'signal_id':f'ensemble:{policy}:{symbol}:{session}','symbol':symbol,
                   'source':'frozen_ensemble','strategy_id':strategy_id,'decision':'no_verified_forward_decision'}
            if row:
                reason={'title':f'Frozen ETF ensemble ({policy}): {symbol}','source':'ETF ensemble research',
                        'model_id':row['model_id'],'observed_at':row['observed_at'],'regime':row.get('regime'),
                        'votes':row.get('votes'),'policy':policy}
                entry.update(model_id=row['model_id'],signal=row['signals'][policy],observed_at=row['observed_at'],
                             decision=sim.plan_binary(state['shadows'][strategy_id],symbol,session,reason,row['signals'][policy]))
            registry.append(entry)
    from . import portfolio_risk as risk
    shadow=state['shadows'][risk.ETF]
    state['risk_exits']=risk.exits(shadow,session)
    for symbol in ETFS:
        row=read_decision(store,symbol,session,now)
        entry={'signal_id':f'portfolio-risk:{symbol}:{session}','symbol':symbol,'source':'frozen_ensemble',
               'strategy_id':risk.ETF,'decision':'no_verified_forward_decision'}
        if row:
            signal=row['signals']['majority']
            reason={'title':f'Risk-managed frozen majority: {symbol}','source':'ETF ensemble research',
                    'model_id':row['model_id'],'observed_at':row['observed_at'],'risk_policy':risk.VERSION}
            if signal==1.:decision=risk.plan(shadow,symbol,session,reason,(market_context or {}).get(symbol))
            elif signal==0.:decision=sim.plan_binary(shadow,symbol,session,reason,0.)
            else:decision='invalid_signal'
            entry.update(model_id=row['model_id'],signal=signal,observed_at=row['observed_at'],decision=decision,
                         market_context=(market_context or {}).get(symbol))
        registry.append(entry)
    state['decision_audit']=etf_audit
    state['signals']=registry


def run_family(store,broker,now,family):
    day=now.astimezone(NY).date();session=str(day)
    cal=broker.get('/v2/calendar',params={'start':str(day-timedelta(days=10)),'end':session})
    days=sorted({x['date'] for x in cal})
    if not days or days[-1]!=session:return {'status':'not_session'}
    if len(days)<2:raise ValueError('Previous session unknown')
    previous=days[-2]
    close=next(x['close'] for x in cal if x['date']==session)
    local=now.astimezone(NY)
    hour,minute=map(int,close.split(':')[:2])
    if local.hour*60+local.minute<hour*60+minute+30:return {'status':'before_close_buffer'}
    state=deepcopy(initialize_family(store,family))
    expected=state['last_session']
    if expected and expected>=session:return {'status':'already_saved'}
    # Additive challenger registration preserves pre-existing family ledgers.
    for strategy_id in sim.SHADOWS[family]:
        state['shadows'].setdefault(strategy_id,{**empty(),'strategy_id':strategy_id})
    ledgers={state['primary']['strategy_id']:state['primary'],**state['shadows']}
    benchmark=state['benchmark']
    symbols=set(sim.benchmark_symbols(family))
    for ledger in (*ledgers.values(),benchmark):
        symbols.update(ledger['positions']);symbols.update(ledger['pending'])
    # Include sold-at-open positions for closing attribution.
    opening=outstanding_open(store,state,session) if family=='quant' else None
    recovered_open=None
    if opening and opening['session']<session:
        # Carry observed fills through a missed close without inventing a
        # historical close valuation or signal. The next close records a gap.
        recovered_open=opening
        for field in ('cash','positions','pending','trades','equity','execution_audit','valuation_complete'):
            state['primary'][field]=deepcopy(opening['ledger'][field])
        symbols.update(state['primary']['positions'])
        opening=None
    if opening:symbols.update(opening['marks'])
    marks=prices(broker,symbols,session,now)
    for ledger in ledgers.values():
        last=ledger['last_session']
        if opening and ledger is state['primary']:advance(ledger,session,marks,now,previous,opening=opening)
        else:advance(ledger,session,marks,now,previous)
        if last and last!=previous:ledger['history'][-1]['gap_before']=True
    last=benchmark['last_session']
    sim.advance_benchmark(benchmark,family,session,marks,now,previous)
    if last and last!=previous:benchmark['history'][-1]['gap_before']=True
    if family=='alternative':alternative_decisions(state,store,broker,now,day,session)
    else:
        from .event_scoring import recent_moves
        market_context={}
        try:recent_moves(broker,set(ETFS),day,now,market_context)
        except Exception:log.warning('ETF portfolio risk context unavailable')
        etf_decisions(state,store,now,session,market_context)
    state['comparisons']={key:sim.compare(ledger,benchmark) for key,ledger in ledgers.items()}
    from . import portfolio_risk as risk
    state['portfolio_risk']={key:risk.diagnostics(ledger,benchmark,key) for key,ledger in {**ledgers,benchmark['strategy_id']:benchmark}.items()}
    # Explicit new risk intent sizes and blocked entries for audit/UI.
    for key in risk.RULES:
        if key not in ledgers:continue
        state['portfolio_risk'][key]['planned_buys']=[{'symbol':s,'budget':p['budget'],'group':risk.group(key,s),
            'target_budget':p['reason'].get('target_budget'),'binding_limit':p['reason'].get('binding_limit')}
            for s,p in ledgers[key]['pending'].items() if p['side']=='buy']
    from . import research_governance as governance
    g=state.get('governance_state') or governance.initial()
    evidence_delta={};review_delta=[]
    if family=='alternative':
        from . import forward_evidence as evidence
        e=state.get('forward_evidence_state') or evidence.initial()
        # Resolve only earlier observations, then freeze candidates before
        # admitting this session's new decisions. Commit together with ledger.
        governance.stamp_predictions(g,state['signals'],session)
        evidence_delta=evidence.resolve(e,broker,day,now)
        review_delta.extend(governance.review_weights(g,e['learning_rows'],session,e.get('cohorts',{})))
        evidence_delta['admission']=evidence.admit(e,state['signals'],session,now)
        state['forward_evidence_state']=e
        state['forward_evidence']=evidence.summary(e)
    review_delta.extend(governance.review_portfolios(g,family,ledgers,benchmark,store,session))
    state['governance_state']=g
    state['research_governance']=governance.summary(g)
    state.update(last_session=session,updated_at=now.isoformat())
    # The snapshot is a permanent per-session registry, not a duplicate copy
    # of the entire rolling ledger. Full current ledgers update atomically with it.
    snapshot={'schema':sim.SCHEMA,'family':family,'session':session,'observed_at':now.isoformat(),
              'signals':state['signals'],'decisions':state['decision_audit'],'comparisons':state['comparisons'],
              'opening_observation':{'observed_at':opening['observed_at'],'base_digest':opening['base_digest']} if opening else None,
              'recovered_opening_session':recovered_open['session'] if recovered_open else None,
              'policies':{key:{**sim.REGISTRY[key],**({'risk_policy':risk.policy(key)} if key in risk.RULES else {})} for key in (*ledgers,benchmark['strategy_id'])},
              'ingestion_queue':state.get('ingestion_queue'),
              'source_model_policy':state.get('source_model_policy'),
              'forward_evidence_delta':evidence_delta,'research_review_delta':review_delta,
              'risk_exits':state.get('risk_exits',[]),'portfolio_risk':state['portfolio_risk'],
              'ledgers':{key:{'cash':ledger['cash'],'equity':ledger['equity'],'positions':ledger['positions'],
                              'pending':ledger['pending'],'valuation_complete':ledger['valuation_complete'],
                              'execution_audit':ledger['execution_audit'],
                              'fills':[t for t in ledger['trades'] if t['session']==session]}
                         for key,ledger in {**ledgers,benchmark['strategy_id']:benchmark}.items()}}
    if not store.commit_fund_session(family,expected,state,snapshot):
        return {'status':'already_saved'}
    return {'status':'completed','family':family,'session':session,'signals':len(state['signals']),
            'positions':len(state['primary']['positions']),'pending':len(state['primary']['pending'])}


def run(store,broker,now):
    """Compatibility entry point: independently persisted family transitions."""
    return {family:run_family(store,broker,now,family) for family in FAMILY_KEYS}


def run_job(store=None,broker=None,now=None):
    from .storage import Storage
    from .alpaca import Alpaca
    supplied_now=now
    now=now or datetime.now(timezone.utc)
    store=store or Storage()
    initialize(store)
    local=now.astimezone(NY)
    if local.weekday()>=5 or (local.hour,local.minute)<(16,45):
        return discovery(store,now)
    outcomes={}
    for family in FAMILY_KEYS:
        try:
            family_now=supplied_now or datetime.now(timezone.utc)
            if family_now.astimezone(NY).date()!=local.date():
                outcomes[family]={'status':'deferred','reason':'session_rolled_over'}
                continue
            if family=='quant':
                readiness=daily_fund_readiness(store,family_now)
                if readiness not in ('ready','daily_research_exhausted'):
                    outcomes[family]={'status':'deferred','reason':readiness}
                    continue
            # Research may finish during the alternative scan; refresh the clock
            # after checking its lease so a genuine new decision is not treated as future data.
            family_now=supplied_now or datetime.now(timezone.utc)
            if family_now.astimezone(NY).date()!=local.date():
                outcomes[family]={'status':'deferred','reason':'session_rolled_over'}
                continue
            # Three attempts an hour until midnight, so one bad quarter of an hour cannot
            # lose the day. A session that is already saved is never run again.
            key='funds:forward:v2:'+family+':'+local.date().isoformat()+f':{local.hour:02d}'
            if not store.claim_job(key):
                outcomes[family]={'status':'already_running_or_complete'}
                continue
            try:
                result=run_family(store,broker or Alpaca(),family_now,family)
                status=result['status']
                store.complete_job(key,'completed' if status in ('completed','already_saved','not_session') else 'failed',result)
                outcomes[family]=result
            except Exception as exc:
                # A numeric driver code says what the database refused without exposing SQL.
                code=exc.args[0] if exc.args and type(exc.args[0]) is int else None
                store.complete_job(key,'failed',{'error_type':type(exc).__name__+(f' {code}' if code else '')})
                log.exception('midas_funds family=%s failed',family)
                outcomes[family]={'status':'failed','error_type':type(exc).__name__}
        except Exception as exc:
            log.exception('midas_funds family=%s admission failed',family)
            outcomes[family]={'status':'failed','error_type':type(exc).__name__}
    # Retain bounded discovery when no close transition happened.
    if all(x['status'] in ('deferred','already_running_or_complete') for x in outcomes.values()):
        outcomes['discovery']=discovery(store,now)
    return {'status':'family_jobs','families':outcomes}

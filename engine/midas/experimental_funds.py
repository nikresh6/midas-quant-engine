"""Separate forward-only experimental funds. No broker orders or real money.
Persist actual observations and simulated fills in TiDB; no retrospective signals.
"""
from datetime import datetime, timedelta, timezone
from math import isfinite
from copy import deepcopy
from . import simulation as sim
from urllib.parse import quote
from zoneinfo import ZoneInfo
import os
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

def contracts(now):
    today=now.astimezone(NY).date()
    names={normal(v[0]):k for k,v in COMPANIES.items()}
    names.update({normal('BOEING COMPANY'):'BA',normal('RAYTHEON COMPANY'):'RTX',normal('LOCKHEED MARTIN CORP'):'LMT',normal('LEIDOS INNOVATIONS CORPORATION'):'LDOS',normal('GENERAL DYNAMICS INFORMATION TECHNOLOGY INC'):'GD',normal('HUNTINGTON INGALLS INC'):'HII',normal('BOOZ ALLEN HAMILTON INC'):'BAH',normal('PALANTIR USG INC'):'PLTR'})
    payload={'filters':{'award_type_codes':['A','B','C','D'],
        'time_period':[{'start_date':str(today-timedelta(days=30)),'end_date':str(today)}],
        'recipient_search_text':list(dict.fromkeys([v[0] for v in COMPANIES.values()]+['BOEING COMPANY','RAYTHEON COMPANY','GENERAL DYNAMICS INFORMATION TECHNOLOGY INC','LEIDOS INNOVATIONS CORPORATION','HUNTINGTON INGALLS INC','BOOZ ALLEN HAMILTON INC','PALANTIR USG INC'])),
        'award_amounts':[{'lower_bound':1000000}]},
        'fields':['Award ID','Mod','Recipient Name','Action Date','Transaction Amount','Awarding Agency','Transaction Description','generated_internal_id'],
        'limit':100,'page':1,'sort':'Transaction Amount','order':'desc'}
    recipients=payload['filters']['recipient_search_text']
    rows=[]; failures=[]; truncated=False; succeeded=0
    # Isolate failures to bounded batches, rather than losing every recipient.
    for offset in range(0,len(recipients),10):
        batch={**payload,'filters':{**payload['filters'],'recipient_search_text':recipients[offset:offset+10]}}
        try:
            r=requests.post('https://api.usaspending.gov/api/v2/search/spending_by_transaction/',json=batch,timeout=12)
            r.raise_for_status()
            data=r.json()
            if not isinstance(data.get('results'),list):raise ValueError('Invalid award response')
            rows.extend(data['results']);succeeded+=1
            truncated=truncated or bool(data.get('page_metadata',{}).get('hasNext'))
        except (requests.RequestException,ValueError) as exc:
            status=getattr(getattr(exc,'response',None),'status_code',None)
            failures.append({'error':type(exc).__name__,'http_status':status})
            log.warning('midas_funds USAspending batch=%s failed=%s http=%s',offset//10+1,type(exc).__name__,status)
            if status==429:break
    events=[]
    for row in rows:
        symbol=names.get(normal(row.get('Recipient Name')))
        uid=row.get('generated_internal_id')
        start=str(row.get('Action Date') or '')
        amount=money(row.get('Transaction Amount'))
        mod=row.get('Mod')
        if not symbol or not uid or mod is None or not str(today-timedelta(days=30))<=start<=str(today) or amount<1000000:continue
        events.append({'id':'transaction:'+str(uid)+':'+str(mod)+':'+start,'symbol':symbol,'source':'USAspending',
            'title':f'{symbol} reported ${amount:,.0f} in federal contract funding',
            'amount_kind':'positive_transaction_obligation',
            'agency':str(row.get('Awarding Agency') or 'US government'),
            'detail':str(row.get('Transaction Description') or 'Federal contract record')[:500],
            'amount':amount,'event_date':start,'observed_at':now.isoformat(),
            'url':'https://www.usaspending.gov/award/'+quote(str(uid),safe=''),
            'caveat':'Positive contract transaction obligation, not necessarily new revenue. Action date is not the publication date.'})
    events=list({event['id']:event for event in events}.values())
    return events,{'status':'unavailable' if not succeeded else 'partial' if failures or truncated else 'ok',
                    'count':len(events),'checked_at':now.isoformat(),
                    'successful_batches':succeeded,'failed_batches':failures,'truncated':truncated,
                    'note':f'Checks {len(COMPANIES)} parent companies and selected subsidiaries for positive contract transactions of $1M or more over 30 days. Defense records may be delayed; this is not a real-time announcement feed.'}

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

def insiders(now,seen):
    agent=os.getenv('MIDAS_SEC_USER_AGENT','').strip()
    if '@' not in agent:
        return [],{'status':'setup_required','note':'Needs a real contact email for SEC access before we can check insider purchases.'}
    s=requests.Session()
    s.headers['User-Agent']=agent
    cutoff=str(now.astimezone(NY).date()-timedelta(days=7))
    events=[];errors=0
    # Bound work per run. Rotate issuer coverage instead of unbounded scraping.
    symbols=list(COMPANIES)
    offset=(now.astimezone(NY).date().toordinal()*5)%len(symbols)
    for symbol in (symbols+symbols)[offset:offset+5]:
        cik=COMPANIES[symbol][1]
        try:
            r=s.get(f'https://data.sec.gov/submissions/CIK{cik:010d}.json',timeout=6);r.raise_for_status()
            recent=r.json()['filings']['recent']
            for i,form in enumerate(recent['form'][:40]):
                if form!='4' or recent['filingDate'][i]<cutoff:continue
                accession=recent['accessionNumber'][i]
                uid='form4:'+accession
                if uid in seen:continue
                document=recent['primaryDocument'][i].split('/')[-1]
                # SEC often gives an XSL display path; fetch the underlying XML.
                if not document.endswith('.xml') or not re.fullmatch(r'[A-Za-z0-9_.-]+',document):continue
                url=f'https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace("-","")}/{document}'
                try:
                    d=s.get(url,timeout=6);d.raise_for_status()
                    amount=parse_form4(d.content,symbol)
                except (requests.RequestException,ValueError,ET.ParseError) as exc:
                    errors+=1
                    status=getattr(getattr(exc,'response',None),'status_code',None)
                    log.warning('midas_funds SEC filing unavailable symbol=%s http=%s error=%s',symbol,status,type(exc).__name__)
                    if status==429:
                        return events,{'status':'partial','count':len(events),'checked_at':now.isoformat(),
                                       'note':'SEC rate limit reached; remaining issuers deferred.','errors':errors}
                    continue
                if amount>=25000:
                    events.append({'id':uid,'symbol':symbol,'source':'SEC Form 4','title':f'Company insider reported buying ${amount:,.0f} of {symbol} stock',
                        'detail':'Direct non-derivative code P acquisition; purchase may be open-market or private.',
                        'amount':amount,'event_date':recent['filingDate'][i],'observed_at':now.isoformat(),'url':url,
                        'caveat':'Disclosed purchase, not proof of future returns or unlawful insider trading.'})
        except (requests.RequestException,ValueError,KeyError,IndexError,ET.ParseError) as exc:
            errors+=1
            status=getattr(getattr(exc,'response',None),'status_code',None)
            log.warning('midas_funds SEC issuer unavailable symbol=%s http=%s error=%s',symbol,status,type(exc).__name__)
            if status==429:break
    return events,{'status':'partial' if errors else 'ok','count':len(events),'checked_at':now.isoformat(),'errors':errors,
                   'note':'Checks five companies per day for reported insider purchases of $25,000 or more. Coverage is intentionally bounded.'}

SCAN_KEY='experimental-funds:discovery:v2'

def congressional(now):
    """Private research use only; no wholesale dataset publication.
    Provider data is not independently verified against original filings.
    """
    today=now.astimezone(NY).date()
    r=requests.get('https://quantengines.com/api/v1/trades/recent/list',
                   params={'limit':100,'skip':0},timeout=12)
    r.raise_for_status()
    rows=r.json().get('trades')
    if not isinstance(rows,list):raise ValueError('Unexpected congressional feed')
    valid=[];latest=None
    for row in rows:
        try:
            from datetime import date
            disclosed=date.fromisoformat(row['disclosure_date'])
            traded=date.fromisoformat(row['transaction_date'])
            if not traded<=disclosed<=today:continue
            latest=max(latest or disclosed,disclosed)
            if (today-disclosed).days>14 or row.get('transaction_type','').lower()!='purchase':continue
            if str(row.get('asset_type','')).lower() not in ('stock','equity','common stock'):continue
            symbol=str(row.get('ticker','')).upper()
            if not re.fullmatch(r'[A-Z]{1,5}',symbol) or not row.get('id'):continue
            amounts=re.findall(r'\$([\d,]+)',str(row.get('amount_range','')))
            if not amounts:continue
            lower=int(amounts[0].replace(',',''))
            if lower<1000:continue
            member=str(row.get('politician') or 'Member of Congress')[:120]
            valid.append({'id':'congress:'+str(row['id'])[:150],'symbol':symbol,'source':'Congressional disclosures',
                'title':f'{member} reported buying {symbol}',
                'detail':f"Reported range: {str(row.get('amount_range'))[:80]}; trade date {traded}. Provider report has not been checked against the original filing.",
                'amount':lower,'event_date':str(disclosed),'observed_at':now.isoformat(),
                'url':'https://quantengines.com/api-docs','caveat':'Disclosure may be delayed; amount is the lower bound of a range. Research only until independently verified.',
                'research_only':True})
        except (KeyError,ValueError,TypeError):continue
    stale=latest is None or (today-latest).days>14
    return ([] if stale else valid),{'status':'stale' if stale else 'partial','count':0 if stale else len(valid),
        'checked_at':now.isoformat(),'note':'QuantEngines feed; research-only pending original-filing verification.' if not stale else 'No recent valid disclosure dates returned. Feed is stale or empty.',
        'latest_disclosure':str(latest) if latest else None}

def collect_sources(now,seen):
    events=[];sources={}
    for source,collector in [('USAspending',lambda:contracts(now)),('SEC Form 4',lambda:insiders(now,seen)),('Congressional disclosures',lambda:congressional(now))]:
        try:
            found,info=collector();events.extend(found);sources[source]=info
        except Exception as exc:
            log.warning('midas_funds source unavailable source=%s error=%s http=%s',source,type(exc).__name__,getattr(getattr(exc,'response',None),'status_code',None))
            sources[source]={'status':'unavailable','note':'Source request failed. No trades were created from this source.',
                'error':type(exc).__name__,'http_status':getattr(getattr(exc,'response',None),'status_code',None),'checked_at':now.isoformat()}
    return events,sources

def discovery(store,now):
    # Separate key: weekend/manual scans never change fund positions or overwrite a close ledger.
    key='funds:discovery:'+now.astimezone(NY).strftime('%Y%m%d:%H')
    if not store.claim_job(key):return {'status':'already_running_or_complete'}
    try:
        state=read_funds(store) or initialize(store)
        events,sources=collect_sources(now,set(state['alternative']['seen']))
        store.set_state(SCAN_KEY,{'events':events[:200],'sources':sources,'checked_at':now.isoformat()})
        store.complete_job(key,'completed',{'count':len(events),'sources':sources})
        log.info('midas_funds discovery count=%s sources=%s',len(events),{k:v['status'] for k,v in sources.items()})
        return {'status':'discovery_completed','count':len(events)}
    except Exception as exc:
        store.complete_job(key,'failed',{'error_type':type(exc).__name__})
        log.exception('midas_funds discovery failed')
        return {'status':'failed'}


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
    for family,state in families.items():
        if state is None:continue
        result[family]=state['primary']
        result['family_updates'][family]={'session':state['last_session'],'updated_at':state.get('updated_at')}
        result['decision_audit']['alternative' if family=='alternative' else 'etf']=state['decision_audit']
        result['signal_registry'][family]={'session':state['last_session'],'signals':state['signals']}
        result['shadow_portfolios'].update(state['shadows'])
        result['benchmarks'][sim.BENCHMARK[family]]=state['benchmark']
        result['comparisons'].update(state['comparisons'])
        if family=='alternative':
            for k in ('events','sources','learning_state','learning','scoring_version'):
                if k in state:result[k]=state[k]
            # Preserve the existing frontend's alternative source freshness meaning.
            result['updated_at']=state.get('updated_at')
    return result


def alternative_decisions(state,store,broker,now,day,session):
    alt=state['primary']
    events,sources=collect_sources(now,set(alt['seen']))
    for symbol,pos in alt['positions'].items():
        if (day-type(day).fromisoformat(pos['entry_session'])).days>=28:
            alt['pending'][symbol]={'side':'sell','session':session,'reason':{'title':'Sold after the 28-day holding period','source':'Fund policy'}}
    for shadow in state['shadows'].values():
        for symbol,pos in shadow['positions'].items():
            if (day-type(day).fromisoformat(pos['entry_session'])).days>=28:
                shadow['pending'][symbol]={'side':'sell','session':session,'reason':{'title':'Fixed 28-day holding period','source':'Research policy'}}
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
    unseen=[e for e in events if e['id'] not in seen]
    symbols_to_score={e['symbol'] for e in unseen if not e.get('research_only')}
    moves={}
    try:
        moves=recent_moves(broker,symbols_to_score,day,now)
    except Exception:
        log.warning('midas_funds score price data unavailable')
    # SEC financials are optional until the operator configures a real contact.
    revenues={}
    agent=os.getenv('MIDAS_SEC_USER_AGENT','').strip()
    if '@' in agent:
        for symbol in sorted(symbols_to_score):
            try:
                cik=COMPANIES[symbol][1]
                response=requests.get(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json',
                                      headers={'User-Agent':agent},timeout=5)
                response.raise_for_status()
                revenues[symbol]=revenue_from_facts(response.json(),day)
            except Exception:
                log.warning('midas_funds revenue unavailable symbol=%s',symbol)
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
    alternative_audit=[]
    registry=[]
    for event in sorted(unseen,key=lambda x:(-(x.get('assessment',{}).get('score') or 0),-x['amount'],x['id'])):
        if event['id'] in seen:continue
        seen.add(event['id']);new.append(event)
        symbol=event['symbol']
        assessment=event.get('assessment') or {}
        if event.get('research_only'): why='research_only'
        elif assessment.get('decision')!='buy': why='score_or_evidence_gate'
        elif not alt.get('valuation_complete'): why='incomplete_valuation'
        elif symbol in alt['positions']: why='already_held'
        elif symbol in alt['pending']: why='already_pending'
        elif len(alt['positions'])+sum(x['side']=='buy' for x in alt['pending'].values())>=10: why='position_limit'
        else:
            why='buy_planned'
            alt['pending'][symbol]={'side':'buy','session':session,'budget':min(CAPITAL,alt['equity'])*.05,'reason':event}
        alternative_audit.append({'event_id':event['id'],'symbol':symbol,'result':why,
                                  'score':assessment.get('score'),'coverage':assessment.get('coverage')})
        entry={'signal_id':event['id'],'symbol':symbol,'source':event['source'],
               'observed_at':event.get('observed_at'),'event_date':event.get('event_date'),
               'title':event.get('title'),'url':event.get('url'),'amount':event.get('amount'),
               'amount_kind':event.get('amount_kind'),'caveat':event.get('caveat'),
               'assessment':assessment or None,'research_only':bool(event.get('research_only')),
               'decisions':{'alternative-primary':why}}
        score,coverage=sim.fixed_event_score(assessment)
        entry.update(fixed_score=score,fixed_coverage=coverage)
        for key,shadow in state['shadows'].items():
            if event.get('research_only'):decision='research_only'
            elif score is None or score<sim.REGISTRY[key]['threshold']:decision='score_or_evidence_gate'
            else:decision=sim.plan_buy(shadow,symbol,session,event,.05,10)
            entry['decisions'][key]=decision
        registry.append(entry)
    learning.track(learned,unseen,session)
    state['learning_state']=learned
    state['learning']=learning.summary(learned)
    alt['seen']=sorted(seen)
    state['events']=(new+state['events'])[:200]
    state['scoring_version']=VERSION
    state['sources']=sources
    state['decision_audit']=alternative_audit
    state['signals']=registry


def etf_decisions(state,store,now,session):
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
        audit.update(model_id=model,signal=signal,observed_at=latest.get('created_at'))
        reason={'title':f'MiDAS ETF model says {"buy" if signal==1 else "sell"} {symbol}','source':'MiDAS quantitative research',
                'detail':str(model),'event_date':session,'observed_at':now.isoformat(),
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
                             'signal':audit['signal'],'observed_at':audit.get('observed_at'),'decision':audit['result']})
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
    marks=prices(broker,symbols,session,now)
    for ledger in ledgers.values():
        last=ledger['last_session']
        advance(ledger,session,marks,now,previous)
        if last and last!=previous:ledger['history'][-1]['gap_before']=True
    last=benchmark['last_session']
    sim.advance_benchmark(benchmark,family,session,marks,now,previous)
    if last and last!=previous:benchmark['history'][-1]['gap_before']=True
    if family=='alternative':alternative_decisions(state,store,broker,now,day,session)
    else:etf_decisions(state,store,now,session)
    state['comparisons']={key:sim.compare(ledger,benchmark) for key,ledger in ledgers.items()}
    state.update(last_session=session,updated_at=now.isoformat())
    # The snapshot is a permanent per-session registry, not a duplicate copy
    # of the entire rolling ledger. Full current ledgers update atomically with it.
    snapshot={'schema':sim.SCHEMA,'family':family,'session':session,'observed_at':now.isoformat(),
              'signals':state['signals'],'decisions':state['decision_audit'],'comparisons':state['comparisons'],
              'policies':{key:sim.REGISTRY[key] for key in (*ledgers,benchmark['strategy_id'])},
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
            key='funds:forward:v2:'+family+':'+local.date().isoformat()
            if not store.claim_job(key):
                outcomes[family]={'status':'already_running_or_complete'}
                continue
            try:
                result=run_family(store,broker or Alpaca(),family_now,family)
                status=result['status']
                store.complete_job(key,'completed' if status in ('completed','already_saved','not_session') else 'failed',result)
                outcomes[family]=result
            except Exception as exc:
                store.complete_job(key,'failed',{'error_type':type(exc).__name__})
                log.exception('midas_funds family=%s failed',family)
                outcomes[family]={'status':'failed','error_type':type(exc).__name__}
        except Exception as exc:
            log.exception('midas_funds family=%s admission failed',family)
            outcomes[family]={'status':'failed','error_type':type(exc).__name__}
    # Retain bounded discovery when no close transition happened.
    if all(x['status'] in ('deferred','already_running_or_complete') for x in outcomes.values()):
        outcomes['discovery']=discovery(store,now)
    return {'status':'family_jobs','families':outcomes}

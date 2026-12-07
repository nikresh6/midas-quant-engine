"""Separate forward-only experimental funds. No broker orders or real money.
Persist actual observations and simulated fills in TiDB; no retrospective signals.
"""
from datetime import datetime, timedelta, timezone
from math import isfinite
from urllib.parse import quote
from zoneinfo import ZoneInfo
import os
import csv
import io
import hashlib
import time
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

def empty():
    return {'cash':CAPITAL,'capital':CAPITAL,'equity':CAPITAL,'positions':{},
            'pending':{},'trades':[],'history':[],'seen':[],'last_session':None}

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
    batch_size=10
    offset=(now.astimezone(NY).date().toordinal()*batch_size)%len(symbols)
    checked=[]
    for symbol in (symbols+symbols)[offset:offset+batch_size]:
        cik=COMPANIES[symbol][1]
        try:
            time.sleep(.15)
            r=s.get(f'https://data.sec.gov/submissions/CIK{cik:010d}.json',timeout=6);r.raise_for_status()
            checked.append(symbol)
            recent=r.json()['filings']['recent']
            filing_count=0
            for i,form in enumerate(recent['form'][:100]):
                if form!='4' or recent['filingDate'][i]<cutoff:continue
                accession=recent['accessionNumber'][i]
                uid='form4:'+accession
                if uid in seen:continue
                if filing_count>=12:
                    errors+=1
                    break
                filing_count+=1
                document=recent['primaryDocument'][i].split('/')[-1]
                # SEC often gives an XSL display path; fetch the underlying XML.
                if not document.endswith('.xml') or not re.fullmatch(r'[A-Za-z0-9_.-]+',document):continue
                url=f'https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace("-","")}/{document}'
                try:
                    time.sleep(.15)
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
                   'checked_symbols':checked,'universe_size':len(symbols),
                   'note':f'Checks up to {batch_size} of {len(symbols)} issuers per rotating daily cohort for reported insider purchases of $25,000 or more. Filing scans are bounded; zero is not market-wide coverage.'}

SCAN_KEY='experimental-funds:discovery:v2'

def congressional_primary(now):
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

def congressional_fallback(now):
    """CC BY 4.0 CapitolStockWatch normalized feed. Research-only, not original filing verification."""
    today=now.astimezone(NY).date()
    url='https://www.capitolstockwatch.com/data/open-data/congress_trades_latest.csv'
    with requests.get(url,timeout=(5,12),stream=True) as response:
        response.raise_for_status()
        raw=bytearray()
        for chunk in response.iter_content(chunk_size=65536):
            raw.extend(chunk)
            if len(raw)>4_000_000:raise ValueError('Congress feed exceeds bounded download')
    rows=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    required={'filing_date','transaction_date','ticker','security_type','transaction_type','amount_min_usd','filer_name','filing_url'}
    if not required<=set(rows.fieldnames or []):raise ValueError('Unexpected fallback schema')
    latest=None;events={}
    from datetime import date
    for row in rows:
        try:
            disclosed=date.fromisoformat(row['filing_date'])
            traded=date.fromisoformat(row['transaction_date'])
            if not traded<=disclosed<=today:continue
            latest=max(latest or disclosed,disclosed)
            if (today-disclosed).days>14 or row['transaction_type'].strip().lower()!='purchase':continue
            if row['security_type'].strip().lower()!='stock':continue
            symbol=row['ticker'].strip().upper()
            amount=money(row['amount_min_usd'])
            if not re.fullmatch(r'[A-Z]{1,5}',symbol) or amount<1000:continue
            member=row['filer_name'].strip()[:120]
            filing=row['filing_url']
            identity=hashlib.sha256('|'.join([member,symbol,str(traded),str(disclosed),str(amount),filing]).encode()).hexdigest()
            events[identity]={'id':'congress:csw:'+identity,'symbol':symbol,'source':'Congressional disclosures',
                'title':f'{member or "Member of Congress"} reported buying {symbol}',
                'detail':f'Reported minimum ${amount:,.0f}; trade date {traded}. CapitolStockWatch, CC BY 4.0; original filing unverified.',
                'amount':amount,'event_date':str(disclosed),'observed_at':now.isoformat(),
                'url':'https://www.capitolstockwatch.com/','provider':'CapitolStockWatch',
                'research_only':True,'caveat':'Delayed disclosure, range lower bound; research only.'}
        except (KeyError,ValueError,TypeError,AttributeError):continue
    stale=latest is None or (today-latest).days>14
    valid=sorted(events.values(),key=lambda e:(e['event_date'],e['id']),reverse=True)[:100] if not stale else []
    return valid,{'status':'stale' if stale else 'partial','count':len(valid),'checked_at':now.isoformat(),
        'latest_disclosure':str(latest) if latest else None,'provider':'CapitolStockWatch',
        'note':'CapitolStockWatch (CC BY 4.0) fallback; research-only pending original filing verification.' if not stale else 'Fallback feed also stale.'}

def congressional(now):
    try:
        events,info=congressional_primary(now)
        if info['status']!='stale':return events,info
    except Exception as exc:
        info={'status':'unavailable','count':0,'checked_at':now.isoformat(),'note':'Primary congressional feed failed.','error':type(exc).__name__}
    try:
        events,fallback=congressional_fallback(now)
        fallback['primary_status']=info['status']
        return events,fallback
    except Exception as exc:
        info['fallback_error']=type(exc).__name__
        info['note']+=' Fallback unavailable; no congressional decisions.'
        return [],info

def collect_sources(now,seen,store=None):
    events=[];sources={}
    for source,collector in [('USAspending',lambda:contracts(now)),('SEC Form 4',lambda:insiders(now,seen)),('Congressional disclosures',lambda:congressional(now))]:
        try:
            cache=store.get_state('experimental-funds:sec-scan:v1') if store is not None and source=='SEC Form 4' else None
            if cache and cache.get('checked_at'):
                try:age=(now-datetime.fromisoformat(cache['checked_at'])).total_seconds()
                except (ValueError,TypeError):age=-1
            else:age=-1
            if cache and 0<=age<21600 and cache.get('info',{}).get('status')=='ok':
                found,info=cache['events'],cache['info']
            else:
                found,info=collector()
                if store is not None and source=='SEC Form 4' and info.get('status')=='ok':
                    store.set_state('experimental-funds:sec-scan:v1',{'events':found,'info':info,'checked_at':now.isoformat()})
            events.extend(found);sources[source]=info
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
        state=initialize(store)
        events,sources=collect_sources(now,set(state['alternative']['seen']),store)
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

def advance(fund,session,marks,now,previous_session=None):
    """Fill only previously persisted intentions on the immediately following session.
    Missing prices leave positions unchanged; no invented marks, no same-day signals.
    """
    if fund['last_session']==session:return
    for symbol,intent in sorted(list(fund['pending'].items()),key=lambda kv:kv[1]['side']!='sell'):
        if intent['session']>=session:continue
        del fund['pending'][symbol]
        if intent['session']!=previous_session or symbol not in marks:
            continue
        side=intent['side'];base=marks[symbol]['open'];pos=fund['positions'].get(symbol)
        px=base*(1+COST if side=='buy' else 1-COST)
        if side=='buy' and not pos:
            budget=min(fund['cash'],intent['budget'])
            qty=int(budget/px*1000000)/1000000
            if qty<=0:continue
            fund['cash']-=qty*px
            fund['positions'][symbol]={'qty':qty,'entry':px,'entry_session':session,'reason':intent['reason']}
        elif side=='sell' and pos:
            qty=pos['qty'];fund['cash']+=qty*px
            del fund['positions'][symbol]
        else:continue
        fund['trades'].append({'symbol':symbol,'side':side,'qty':qty,'price':px,'session':session,
            'recorded_at':now.isoformat(),'reason':intent['reason'],'notional':qty*px,
            'execution':'Simulated IEX session open plus 10 bps adverse cost'})
    complete=True
    for symbol,pos in fund['positions'].items():
        if symbol not in marks:
            complete=False;pos['mark_stale']=True;continue
        pos.update(mark=marks[symbol]['close'],mark_session=session,mark_stale=False)
    equity=fund['cash']+sum(p['qty']*p.get('mark',p['entry']) for p in fund['positions'].values())+sum(r['amount'] for r in fund.get('dividend_receivables',{}).values())
    fund.update(equity=equity,last_session=session,valuation_complete=complete)
    fund['history'].append({'session':session,'equity':equity,'complete':complete})
    fund['history']=fund['history'][-400:]
    fund['trades']=fund['trades'][-500:]
    from .fund_actions import snapshot
    snapshot(fund,session)

def run(store,broker,now):
    day=now.astimezone(NY).date();session=str(day)
    cal=broker.get('/v2/calendar',params={'start':str(day-timedelta(days=95)),'end':session})
    days=sorted({x['date'] for x in cal})
    if not days or days[-1]!=session:return {'status':'not_session'}
    if len(days)<2:raise ValueError('Previous session unknown')
    close=next(x['close'] for x in cal if x['date']==session)
    local=now.astimezone(NY)
    hour,minute=map(int,close.split(':')[:2])
    if local.hour*60+local.minute<hour*60+minute+30:return {'status':'before_close_buffer'}
    state=initialize(store)
    if state['alternative']['last_session']==session:return {'status':'already_saved'}
    alt,quant=state['alternative'],state['quant']
    from .fund_actions import fetch_actions,prepare,relevant_symbols
    symbols=set(alt['positions'])|set(alt['pending'])|set(quant['positions'])|set(quant['pending'])
    marks=prices(broker,symbols,session,now)
    action_symbols=relevant_symbols(alt,session)|relevant_symbols(quant,session)
    actions=None
    try:
        actions=fetch_actions(broker,action_symbols,session)
    except Exception as exc:
        log.warning('midas_funds corporate action feed unavailable: %s',type(exc).__name__)
    for key in ('alternative','quant'):
        fund=state[key]
        try:
            if actions is None and relevant_symbols(fund,session):
                raise ValueError('Corporate action source unavailable')
            prepared=prepare(fund,actions or [],session,days)
            advance(prepared,session,marks,now,days[-2])
            state[key]=prepared
        except Exception as exc:
            # Preserve prior fills, equity and cash when entitlement is uncertain.
            fund['accounting_status']='review_required'
            fund['accounting_blocker']=str(exc)[:180] if isinstance(exc,ValueError) else type(exc).__name__
            fund['valuation_complete']=False
            log.warning('midas_funds accounting review required fund=%s: %s',key,type(exc).__name__)
    alt,quant=state['alternative'],state['quant']
    events,sources=collect_sources(now,set(alt['seen']),store)
    for symbol,pos in alt['positions'].items():
        if alt.get('accounting_status')!='review_required' and (day-type(day).fromisoformat(pos['entry_session'])).days>=28:
            alt['pending'][symbol]={'side':'sell','session':session,'reason':{'title':'Sold after the 28-day holding period','source':'Fund policy'}}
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
    for event in sorted(unseen,key=lambda x:(-(x.get('assessment',{}).get('score') or 0),-x['amount'],x['id'])):
        if event['id'] in seen:continue
        seen.add(event['id']);new.append(event)
        symbol=event['symbol']
        if (symbol in alt['positions'] or symbol in alt['pending'] or len(alt['positions'])+sum(x['side']=='buy' for x in alt['pending'].values())>=10):continue
        if event.get('research_only') or not alt.get('valuation_complete') or event['assessment']['decision']!='buy':continue
        alt['pending'][symbol]={'side':'buy','session':session,'budget':min(CAPITAL,alt['equity'])*.05,'reason':event}
    learning.track(learned,unseen,session)
    state['learning_state']=learned
    state['learning']=learning.summary(learned)
    alt['seen']=sorted(seen)
    state['events']=(new+state['events'])[:200]
    for symbol in ETFS:
        report=store.get_state('analog-latest:'+symbol) or {}
        latest=report.get('latest') or {}
        signal=latest.get('signal')
        model=report.get('model_id')
        if latest.get('date')!=session or signal not in (0.,1.) or not model:continue
        reason={'title':f'MiDAS ETF model says {"buy" if signal==1 else "sell"} {symbol}','source':'MiDAS quantitative research',
                'detail':str(model),'event_date':session,'observed_at':now.isoformat(),
                'caveat':'Research model may not qualify for Alpaca execution; separate forward simulation.'}
        if signal==1 and symbol not in quant['positions'] and quant.get('valuation_complete'):
            quant['pending'][symbol]={'side':'buy','session':session,'budget':min(CAPITAL,quant['equity'])*.2,'reason':reason}
        elif signal==0 and symbol in quant['positions'] and quant.get('accounting_status')!='review_required':
            quant['pending'][symbol]={'side':'sell','session':session,'reason':reason}
    # Recompute matched SPY benchmark from one adjustment vintage; never change fund fills or history.
    try:
        complete=[x['session'] for x in alt['history'] if x.get('complete')]
        if complete:
            response=broker.get('/v2/stocks/bars',data=True,params={'symbols':'SPY','timeframe':'1Day',
                'start':min(complete)+'T00:00:00Z','end':now.isoformat(),'adjustment':'all','feed':'iex','limit':1000,'sort':'asc'})
            if response.get('next_page_token'):raise ValueError('Incomplete benchmark')
            closes={x['t'][:10]:x['c'] for x in response.get('bars',{}).get('SPY',[]) if money(x.get('c')) and x.get('t')}
            if min(complete) not in closes:raise ValueError('Benchmark inception missing')
            anchor=closes[min(complete)]
            state['benchmark']={'symbol':'SPY','start_session':min(complete),'adjustment':'all','checked_at':now.isoformat(),
                'history':[{'session':d,'equity':CAPITAL*closes[d]/anchor} for d in complete if d in closes]}
    except Exception:
        log.warning('midas_funds benchmark unavailable')
        state['benchmark_status']='unavailable'
    else:state['benchmark_status']='ok' if state.get('benchmark') else 'unavailable'
    state.update(sources=sources,updated_at=now.isoformat(),mode='FORWARD_SIMULATION',scoring_version=VERSION)
    # One atomic snapshot holds the state transition; never overwrite existing research keys.
    store.set_state(KEY,state)
    store.state_once('experimental-funds:session:'+session,{k:v for k,v in state.items() if k!='learning_state'})
    return {'status':'completed','signals':len(new),'alternative_positions':len(alt['positions']),
            'quant_positions':len(quant['positions']),'sources':sources}


def run_job(store=None,broker=None,now=None):
    from .storage import Storage
    from .alpaca import Alpaca
    now=now or datetime.now(timezone.utc)
    store=store or Storage()
    initialize(store)
    local=now.astimezone(NY)
    if local.weekday()>=5 or (local.hour,local.minute)<(16,45):
        return discovery(store,now)
    key='funds:forward:'+local.date().isoformat()
    if not store.claim_job(key):return discovery(store,now)
    try:
        result=run(store,broker or Alpaca(),now)
        status=result['status']
        store.complete_job(key,'completed' if status in ('completed','already_saved','not_session') else 'failed',result)
        log.info('midas_funds status=%s signals=%s',status,result.get('signals',0))
        return result
    except Exception as exc:
        store.complete_job(key,'failed',{'error_type':type(exc).__name__})
        log.exception('midas_funds failed')
        return {'status':'failed','error_type':type(exc).__name__}

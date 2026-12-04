"""Separate forward-only experimental funds. No broker orders or real money.
Persist actual observations and simulated fills in TiDB; no retrospective signals.
"""
from datetime import datetime, timedelta, timezone
from math import isfinite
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
    payload={'filters':{'award_type_codes':['A','B','C','D'],
        'time_period':[{'start_date':str(today-timedelta(days=14)),'end_date':str(today)}],
        'recipient_search_text':[v[0] for v in COMPANIES.values()],
        'award_amounts':[{'lower_bound':100000000}]},
        'fields':['Award ID','Recipient Name','Start Date','Award Amount','Awarding Agency','Description','generated_internal_id'],
        'limit':100,'page':1,'sort':'Award Amount','order':'desc','subawards':False}
    r=requests.post('https://api.usaspending.gov/api/v2/search/spending_by_award/',json=payload,timeout=18)
    r.raise_for_status()
    data=r.json()
    if not isinstance(data.get('results'),list):raise ValueError('Invalid award response')
    events=[]
    for row in data['results']:
        symbol=names.get(normal(row.get('Recipient Name')))
        uid=row.get('generated_internal_id')
        start=str(row.get('Start Date') or '')
        amount=money(row.get('Award Amount'))
        if not symbol or not uid or not str(today-timedelta(days=14))<=start<=str(today) or amount<100000000:continue
        events.append({'id':'award:'+str(uid),'symbol':symbol,'source':'USAspending',
            'title':f'{symbol} listed for a ${amount:,.0f} government contract',
            'agency':str(row.get('Awarding Agency') or 'US government'),
            'detail':str(row.get('Description') or 'Federal contract record')[:500],
            'amount':amount,'event_date':start,'observed_at':now.isoformat(),
            'url':'https://www.usaspending.gov/award/'+quote(str(uid),safe=''),
            'caveat':'Award-level cumulative amount, not incremental revenue or confirmed publication date.'})
    return events,{'status':'partial' if data.get('page_metadata',{}).get('hasNext') else 'ok',
                    'count':len(events),'checked_at':now.isoformat(),
                    'note':'Checks nine companies for contracts worth $100 million or more. Defense records can be delayed.'}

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
    offset=(now.astimezone(NY).date().toordinal()%3)*3
    for symbol in symbols[offset:offset+3]:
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
                if not document.endswith('.xml') or not re.fullmatch(r'[A-Za-z0-9_.-]+',document):continue
                url=f'https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace("-","")}/{document}'
                d=s.get(url,timeout=6);d.raise_for_status()
                amount=parse_form4(d.content,symbol)
                if amount>=100000:
                    events.append({'id':uid,'symbol':symbol,'source':'SEC Form 4','title':f'Company insider reported buying ${amount:,.0f} of {symbol} stock',
                        'detail':'Direct non-derivative code P acquisition; purchase may be open-market or private.',
                        'amount':amount,'event_date':recent['filingDate'][i],'observed_at':now.isoformat(),'url':url,
                        'caveat':'Disclosed purchase, not proof of future returns or unlawful insider trading.'})
        except (requests.RequestException,ValueError,KeyError,IndexError,ET.ParseError):
            errors+=1
    return events,{'status':'partial' if errors else 'ok','count':len(events),'checked_at':now.isoformat(),
                   'note':'Checks three companies per day for reported insider purchases of $100,000 or more.'}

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
    equity=fund['cash']+sum(p['qty']*p.get('mark',p['entry']) for p in fund['positions'].values())
    fund.update(equity=equity,last_session=session,valuation_complete=complete)
    fund['history'].append({'session':session,'equity':equity,'complete':complete})
    fund['history']=fund['history'][-400:]
    fund['trades']=fund['trades'][-500:]

def run(store,broker,now):
    day=now.astimezone(NY).date();session=str(day)
    cal=broker.get('/v2/calendar',params={'start':str(day-timedelta(days=10)),'end':session})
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
    symbols=set(alt['positions'])|set(alt['pending'])|set(quant['positions'])|set(quant['pending'])
    marks=prices(broker,symbols,session,now)
    advance(alt,session,marks,now,days[-2]);advance(quant,session,marks,now,days[-2])
    events=[]
    sources={}
    for source,collector in [('USAspending',lambda:contracts(now)),('SEC Form 4',lambda:insiders(now,set(alt['seen'])))]:
        try:
            found,info=collector();events.extend(found);sources[source]=info
        except Exception as exc:
            sources[source]={'status':'unavailable','note':'Source request failed. No trades were created from this source.',
                             'error':type(exc).__name__,'http_status':getattr(getattr(exc,'response',None),'status_code',None),
                             'checked_at':now.isoformat()}
    sources['Congressional disclosures']={'status':'rights_review','note':'Not connected yet. A reliable source and permission to use its records are still needed.'}
    for symbol,pos in alt['positions'].items():
        if (day-type(day).fromisoformat(pos['entry_session'])).days>=28:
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
    symbols_to_score={e['symbol'] for e in unseen}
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
            if other.get('symbol')!=event['symbol'] or other.get('source')==event['source']:continue
            try:
                age=(now-datetime.fromisoformat(other['observed_at'])).total_seconds()
                if 0<=age<=14*86400:independent.add(other['source'])
            except (ValueError,TypeError,KeyError):continue
        event['assessment']=score_event(event,day,revenues.get(event['symbol']),independent,
                                        moves.get(event['symbol']),confirmation_checked,learned['weights'],learned['version'])
    for event in sorted(unseen,key=lambda x:(-(x['assessment']['score'] or 0),-x['amount'],x['id'])):
        if event['id'] in seen:continue
        seen.add(event['id']);new.append(event)
        symbol=event['symbol']
        if (symbol in alt['positions'] or symbol in alt['pending'] or len(alt['positions'])+sum(x['side']=='buy' for x in alt['pending'].values())>=10):continue
        if not alt.get('valuation_complete') or event['assessment']['decision']!='buy':continue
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
        elif signal==0 and symbol in quant['positions']:
            quant['pending'][symbol]={'side':'sell','session':session,'reason':reason}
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
        return {'status':'waiting_for_close'}
    key='funds:forward:'+local.date().isoformat()
    if not store.claim_job(key):return {'status':'already_running_or_complete'}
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

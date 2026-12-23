"""Bounded, incremental alternative-data ingestion. Research only, no order APIs.

Official EDGAR daily master indexes, SEC company facts and USAspending.
Congressional provider records remain unverified and never trade-eligible.
No historical event is assigned a fictitious publication or observation time.
"""
from datetime import date, datetime, timedelta, timezone
from math import isfinite
from hashlib import sha256
from zoneinfo import ZoneInfo
from urllib.parse import quote, urlparse
from html import unescape
from copy import deepcopy
import json
import os
import re
import time
import logging
import threading
import xml.etree.ElementTree as ET
import requests

NY=ZoneInfo('America/New_York')
log=logging.getLogger(__name__)
# v4 (2026-12-23) reads the SEC's real daily index format and looks for defence
# awards when they become public. Storage keys keep their v3 prefix so nothing
# already observed is replayed as new.
VERSION='alternative-ingestion-v4'
PREFIX='alt-ingest:v3:'
MAP_KEY=PREFIX+'issuer-map'
SEC_BACKOFF_KEY=PREFIX+'sec-access-backoff:v1'
SEC_REQUEST_LOCK=threading.Lock()
SEC_LAST_REQUEST=0.
MAX_ARCHIVE_INDEX_BYTES=32_000_000
SCAN_KEY=PREFIX+'latest'
SEC_ROOT='https://www.sec.gov/Archives/'
SEC_MAP='https://www.sec.gov/files/company_tickers_exchange.json'
SEC_SUBMISSIONS='https://data.sec.gov/submissions/CIK{cik:010d}.json'
SEC_LIVE_KEY=PREFIX+'live-discovery:v1'
SEC_FEEDS={form:'https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type='+form+'&owner='+('only' if form=='4' else 'exclude')+'&count=100&output=atom' for form in ('4','8-K')}
MAX_SUBMISSIONS_PER_SCAN=4
MAX_LIVE_QUEUE=400
SEC_MAP_TTL=14*86400
SEC_FACTS_TTL=14*86400
USA_URL='https://api.usaspending.gov/api/v2/search/spending_by_transaction/'
CONGRESS_URL='https://quantengines.com/api/v1/trades/recent/list'
CONGRESS_RECENT='https://congressinfor-production.up.railway.app/trades/recent'
FMP_ROOT='https://financialmodelingprep.com/stable/'
MAX_SEC_DOCS=24
MAX_8K_DOCS=6
MAX_INDEX_FETCHES=2
MAX_FACTS=12
MAX_EVENTS=1500
MAX_CLOSE_EVENTS=200
MAX_SEC_OWNER_ONLY=6
MAX_SEC_SECONDS=90
MAX_INDEX_BYTES=4_000_000
MAX_FILING_BYTES=4_000_000
MAX_FACT_BYTES=16_000_000
CONTRACT_BATCH=10
CONTRACT_BATCHES_PER_RUN=2
CONTRACT_PAGES=2
MIN_CONTRACT=1_000_000
# USAspending withholds Defense Department awards for 90 days. Without names the
# search answers in about two seconds; with them it needs forty.
DEFENCE_DAYS=(89,96)
DEFENCE_PAGES=6
DEFENCE_DAYS_PER_RUN=2
DEFENCE_KEY=PREFIX+'defence:v1'
DEFENCE_AGENCY='Department of Defense'
# Legal names defence awards use for listed parents and their wholly owned units.
# Joint ventures and anything uncertain are left out rather than guessed.
DEFENCE_NAMES={'LOCKHEED MARTIN CORPORATION':'LMT','SIKORSKY AIRCRAFT CORPORATION':'LMT','THE BOEING COMPANY':'BA',
    'NORTHROP GRUMMAN SYSTEMS CORPORATION':'NOC','NORTHROP GRUMMAN CORPORATION':'NOC','RTX CORPORATION':'RTX',
    'GENERAL DYNAMICS MISSION SYSTEMS, INC.':'GD','GENERAL DYNAMICS LAND SYSTEMS INC.':'GD','BATH IRON WORKS CORPORATION':'GD',
    'ELECTRIC BOAT CORPORATION':'GD','NATIONAL STEEL AND SHIPBUILDING COMPANY':'GD','HUNTINGTON INGALLS INCORPORATED':'HII','HII MISSION TECHNOLOGIES CORP':'HII',
    'L3HARRIS TECHNOLOGIES, INC.':'LHX','L3HARRIS TECHNOLOGIES INTEGRATED SYSTEMS L.P.':'LHX','L3 TECHNOLOGIES, INC.':'LHX',
    'SCIENCE APPLICATIONS INTERNATIONAL CORPORATION':'SAIC','CACI, INC. - FEDERAL':'CACI','CACI TECHNOLOGIES, LLC':'CACI',
    'KBR SERVICES, LLC':'KBR','KBR WYLE SERVICES, LLC':'KBR','AECOM TECHNICAL SERVICES, INC.':'ACM','MICROSOFT CORPORATION':'MSFT',
    'AMAZON WEB SERVICES, INC.':'AMZN','FEDERAL EXPRESS CORPORATION':'FDX','GENERAL ELECTRIC COMPANY':'GE'}
MIN_PURCHASE=25_000
# Search targets, NOT a verified list of government contractors or a liquidity
# screen. Resolve current legal names from SEC; never guess a subsidiary.
CONTRACT_TARGETS=tuple(dict.fromkeys("""
LMT NOC GD RTX BA LHX LDOS HII PLTR ACN IBM MSFT ORCL HON CAT DE GE TXT BAH CACI SAIC KBR J OSK MCK CVS PFE MRK FDX UPS
AMZN GOOGL META AAPL CSCO DELL HPQ HPE INTC AMD NVDA MU QCOM AVGO TXN ADI ON NXPI MCHP AMAT LRCX KLAC ASML
ANET PANW CRWD FTNT ZS NET SNOW NOW CRM ADBE INTU ADSK CDW IT JNPR WDC STX NTAP PSTG VRT SMCI
BWXT HWM HEI TDG CW MOG-A AIR AVAV KTOS MRCY DRS AXON RKLB IRDM VSAT SATS ASTS
EMR ETN ROK PH ITW MMM DOV IEX XYL WAB GEV CMI PCAR FLS RRX FTV AIT GWW FAST URI
PWR FLR ACM TTEK WSP FIX EME MYRG MTZ PRIM STRL VMC MLM NUE STLD CLF
UNH ELV CI HUM CNC MOH CAH COR BDX ABT TMO DHR MDT BAX BMY LLY JNJ GILD AMGN
DAL UAL AAL LUV CSX UNP NSC CNI CP ODFL XPO CHRW EXPD GXO R
XOM CVX COP OXY SLB HAL BKR EOG VLO MPC PSX LNG KMI WMB
""".split()))
ALIASES={'BOEING COMPANY':'BA','RAYTHEON COMPANY':'RTX','LOCKHEED MARTIN CORP':'LMT',
         'LEIDOS INNOVATIONS CORPORATION':'LDOS','GENERAL DYNAMICS INFORMATION TECHNOLOGY INC':'GD',
         'HUNTINGTON INGALLS INC':'HII','BOOZ ALLEN HAMILTON INC':'BAH','PALANTIR USG INC':'PLTR',
         'LEIDOS INC':'LDOS'}
MATERIAL_ITEMS={'1.01','1.02','1.03','2.01','2.02','2.03','2.04','2.05','2.06','3.01','3.02','4.01','4.02','5.01','5.02','5.07','8.01'}
ITEM_TITLES={
 'entry into a material definitive agreement':'1.01','termination of a material definitive agreement':'1.02',
 'bankruptcy or receivership':'1.03','completion of acquisition or disposition of assets':'2.01',
 'results of operations and financial condition':'2.02','creation of a direct financial obligation':'2.03',
 'triggering events that accelerate or increase a direct financial obligation':'2.04',
 'costs associated with exit or disposal activities':'2.05','material impairments':'2.06',
 'notice of delisting or failure to satisfy a continued listing rule or standard':'3.01',
 'unregistered sales of equity securities':'3.02','changes in registrant’s certifying accountant':'4.01',
 'non-reliance on previously issued financial statements':'4.02','changes in control of registrant':'5.01',
 'departure of directors or certain officers':'5.02','submission of matters to a vote of security holders':'5.07',
 'other events':'8.01'}


def dayof(now):return now.astimezone(NY).date()
def normalized(s):return re.sub(r'[^A-Z0-9]','',str(s).upper())
def ticker(s):return str(s or '').strip().upper().replace('.','-')
def valid_ticker(s):return bool(re.fullmatch(r'[A-Z]{1,5}(?:-[A-Z])?',s))
def positive(x):
    try:
        if isinstance(x,bool):return 0.
        v=float(x)
        return v if isfinite(v) and v>0 else 0.
    except (TypeError,ValueError):return 0.
def age(now,stamp):
    try:
        then=datetime.fromisoformat(stamp)
        seconds=(now-then).total_seconds()
        return seconds if seconds>=0 else float('inf')
    except (TypeError,ValueError):return float('inf')
def iso_day(v):
    if not isinstance(v,str):raise ValueError('date missing')
    return date.fromisoformat(v[:10])
def status(exc):return getattr(getattr(exc,'response',None),'status_code',None)
def error(exc):return {'error':type(exc).__name__,'http_status':status(exc) or getattr(exc,'http_status',None)}
def sec_backoff(store,now):
    state=store.get_state(SEC_BACKOFF_KEY) or {}
    try:
        if datetime.fromisoformat(state['retry_at'])>now:return state
    except (KeyError,TypeError,ValueError):pass
    return None

class SECBackoff(RuntimeError):
    def __init__(self,state):
        super().__init__('SEC access cooldown active')
        self.http_status=state.get('http_status')

def identity(x):return sha256(str(x).encode()).hexdigest()[:24]
def sec_agent():return os.getenv('MIDAS_SEC_USER_AGENT','').strip()


class SECClient:
    """Sequential requests below the SEC fair-access ceiling, bounded response sizes."""
    def __init__(self,agent,store=None,now=None):
        self.store=store
        self.now=now or datetime.now(timezone.utc)
        self.access=sec_backoff(store,self.now) if store is not None else None
        if '@' not in agent:raise ValueError('SEC contact user agent required')
        self.session=requests.Session()
        self.session.headers.update({'User-Agent':agent,'Accept-Encoding':'gzip, deflate','Accept':'application/json, application/atom+xml, application/xml, text/plain, */*'})
        self.last=0.
        self.blocked=bool(self.access)
    def get(self,url,cap):
        # Render runs one Uvicorn worker. Serialize across live, facts and
        # archive clients, and recheck the persisted cooldown inside the lock.
        with SEC_REQUEST_LOCK:
            return self._get_locked(url,cap)

    def _get_locked(self,url,cap):
        global SEC_LAST_REQUEST
        if self.store is not None:
            active=sec_backoff(self.store,self.now)
            if active:self.access=active;self.blocked=True
        if self.blocked:raise SECBackoff(self.access or {})
        parsed=urlparse(url)
        if parsed.scheme!='https' or parsed.hostname not in ('www.sec.gov','data.sec.gov') or parsed.username or parsed.password:raise ValueError('invalid SEC host')
        time.sleep(max(0.,.5-(time.monotonic()-SEC_LAST_REQUEST)))
        SEC_LAST_REQUEST=time.monotonic()
        self.last=SEC_LAST_REQUEST
        with self.session.get(url,timeout=(4,8),stream=True,allow_redirects=False) as r:
            if r.status_code in (403,429):
                # Never switch hosts, proxies, identities or credentials to evade
                # SEC access restrictions. The circuit is shared across live scans,
                # facts and archive jobs, including process restarts.
                self.blocked=True
                delay=21600 if r.status_code==403 else 3600
                raw=r.headers.get('Retry-After','')
                if raw.isdigit():delay=max(delay,int(raw))
                else:
                    try:
                        from email.utils import parsedate_to_datetime
                        delay=max(delay,int((parsedate_to_datetime(raw)-self.now).total_seconds()))
                    except (ValueError,TypeError,OverflowError):pass
                # Retain only a bounded reference token and fixed policy labels,
                # never raw error HTML or user-identifying response details.
                reason='access denied' if r.status_code==403 else 'rate limited'
                reference=None
                try:
                    first=next(r.iter_content(4096),b'')[:4096].decode('utf-8','replace')
                    if 'undeclared automated tool' in first.lower():reason='undeclared automated tool'
                    elif 'request rate threshold' in first.lower():reason='request rate threshold exceeded'
                    match=re.search(r'Reference\s*#\s*([0-9a-f.]{5,100})\b',first,re.I)
                    if match:reference=match.group(1)
                except (AttributeError,TypeError,requests.RequestException,StopIteration):pass
                # Honor the full provider Retry-After; no shortened cooldown.
                try:retry_at=(self.now+timedelta(seconds=delay)).isoformat()
                except OverflowError:retry_at=datetime.max.replace(tzinfo=timezone.utc).isoformat()
                self.access={'http_status':r.status_code,'host':urlparse(url).hostname,
                             'checked_at':self.now.isoformat(),'endpoint':parsed.path[:180],
                             'retry_at':retry_at,'reason':reason,'reference':reference}
                if self.store is not None:self.store.set_state(SEC_BACKOFF_KEY,self.access)
                log.warning('midas_sec_access status=%s host=%s endpoint=%s retry_at=%s reason=%s reference=%s',r.status_code,self.access['host'],self.access['endpoint'],self.access['retry_at'],reason,reference)
            r.raise_for_status()
            if r.status_code!=200:raise ValueError('unexpected SEC response')
            out=bytearray()
            for chunk in r.iter_content(65536):
                out.extend(chunk)
                if len(out)>cap:raise ValueError('SEC response exceeds bounded size')
            return bytes(out)
    def close(self):self.session.close()


def parse_issuer_map(payload):
    fields=payload['fields'];data=payload['data']
    if not isinstance(fields,list) or not isinstance(data,list) or len(data)>20000:raise ValueError('invalid SEC issuer map')
    columns=[fields.index(k) for k in ('cik','name','ticker','exchange')]
    out={}
    for row in data:
        try:
            cik,name,symbol,exchange=[row[i] for i in columns]
            symbol=ticker(symbol);cik=int(cik)
            if cik<=0 or not valid_ticker(symbol) or str(exchange).lower() not in ('nyse','nasdaq','nyse american','nyse arca'):continue
            if not isinstance(name,str) or not name.strip():continue
            out[symbol]={'cik':cik,'name':name,'exchange':exchange}
        except (ValueError,TypeError,IndexError):continue
    if not out:raise ValueError('empty SEC issuer map')
    return out


def issuer_map(store,client,now):
    cached=store.get_state(MAP_KEY) or {}
    if cached.get('issuers') and age(now,cached.get('checked_at'))<SEC_MAP_TTL:return cached['issuers'],{'status':'cached','checked_at':cached['checked_at']}
    if client and not client.blocked:
        try:
            issuers=parse_issuer_map(json.loads(client.get(SEC_MAP,MAX_INDEX_BYTES)))
            store.set_state(MAP_KEY,{'issuers':issuers,'checked_at':now.isoformat()})
            return issuers,{'status':'ok','checked_at':now.isoformat()}
        except Exception as exc:
            info=error(exc)
    else:info=({'error':'SEC access cooldown active',**(getattr(client,'access',None) or {})} if client else {'error':'SEC contact user agent not configured'})
    if cached.get('issuers') and age(now,cached.get('checked_at'))<30*86400:
        return cached['issuers'],{'status':'stale','checked_at':cached['checked_at'],**info}
    return {},{'status':'unavailable',**info}


def parse_index(raw,day,issuers):
    """Deduplicate accessions; owner-only rows enter a bounded XML verification queue."""
    text=raw.decode('latin-1')
    # Daily files say "File Name" and 20261218; the quarterly ones say "Filename" and 2026-12-18.
    if not re.search(r'^CIK\|Company Name\|Form Type\|Date Filed\|File ?[Nn]ame',text,re.M):raise ValueError('invalid EDGAR master index')
    by_cik={}
    for s,r in issuers.items():by_cik.setdefault(r['cik'],[]).append(s)
    unique={};total4=0;total8=0;unmatched=0
    all_accessions=set()
    for line in text.splitlines():
        fields=line.split('|')
        if len(fields)!=5 or fields[2] not in ('4','8-K'):continue
        cik,name,form,filing,path=(f.strip() for f in fields)
        if re.fullmatch(r'\d{8}',filing):filing=f'{filing[:4]}-{filing[4:6]}-{filing[6:]}'
        if filing!=str(day) or not re.fullmatch(r'edgar/data/[0-9]+/[0-9]{10}-[0-9]{2}-[0-9]{6}\.txt',path):continue
        accession=path.split('/')[-1][:-4]
        if accession not in all_accessions:
            all_accessions.add(accession)
            if form=='4':total4+=1
            else:total8+=1
        if not cik.isdigit():continue
        path_cik=int(path.split('/')[2])
        match=int(cik) if int(cik) in by_cik else path_cik if path_cik in by_cik else None
        if match is None and form!='4':continue
        prior=unique.get(accession)
        if prior and (prior.get('issuer_cik') is not None or match is None):continue
        # A CIK with multiple share classes needs XML ticker confirmation for Form 4.
        # An owner-only row is not an issuer match; XML must identify both.
        symbols=sorted(by_cik.get(match,[]))
        unique[accession]={'accession':accession,'path':path,'form':form,'filing_date':filing,
                           'issuer_cik':match,'symbols':symbols}
    unmatched=len(all_accessions)-sum(r.get('issuer_cik') is not None for r in unique.values())
    return {'rows':sorted(unique.values(),key=lambda r:r['accession']),
            'index_form4':total4,'index_8k':total8,'unmatched_accessions':unmatched}


def historical_index(client,day,issuers):
    """Official quarter index fallback only for a missing historical daily index."""
    quarter=(day.month-1)//3+1
    url=SEC_ROOT+f'edgar/daily-index/{day.year}/QTR{quarter}/master.{day:%Y%m%d}.idx'
    try:return parse_index(client.get(url,MAX_INDEX_BYTES),day,issuers)
    except requests.HTTPError as exc:
        if status(exc)!=404 or client.blocked:raise
    # No fallback on 403/429. The full index contains the same official
    # accession records and is filtered to the exact predetermined filing day.
    full=SEC_ROOT+f'edgar/full-index/{day.year}/QTR{quarter}/master.idx'
    return parse_index(client.get(full,MAX_ARCHIVE_INDEX_BYTES),day,issuers)


def submission_xml(raw):
    # Full EDGAR submission text contains SGML DOCUMENT/TEXT/XML wrappers.
    # Extract one ownership document, not the HTML rendering or exhibits.
    matches=re.findall(rb'<ownershipDocument(?:\s[^>]*)?>.*?</ownershipDocument\s*>',raw,re.I|re.S)
    if len(matches)!=1:raise ValueError('ownership XML missing or ambiguous')
    return ET.fromstring(matches[0])


def parse_purchase(raw,row,issuers,now):
    root=submission_xml(raw)
    # Namespace handling only on the parsed ownership XML.
    for node in root.iter():
        if '}' in node.tag:node.tag=node.tag.rsplit('}',1)[-1]
    if root.findtext('documentType','').strip()!='4':return None
    symbol=ticker(root.findtext('./issuer/issuerTradingSymbol'))
    cik=root.findtext('./issuer/issuerCik','')
    if not cik.isdigit() or symbol not in issuers or int(cik)!=issuers[symbol]['cik']:return None
    # An index CIK may be a reporting owner rather than the issuer. The
    # authoritative ownership XML issuer CIK and ticker must agree with the map.
    # Do not require an index match for owner-only discoveries.
    txs=[];today=dayof(now);filing=iso_day(row['filing_date'])
    for tx in root.findall('./nonDerivativeTable/nonDerivativeTransaction'):
        if (tx.findtext('./transactionCoding/transactionCode')!='P' or
            tx.findtext('./transactionAmounts/transactionAcquiredDisposedCode/value')!='A' or
            tx.findtext('./ownershipNature/directOrIndirectOwnership/value')!='D' or
            tx.findtext('./transactionCoding/equitySwapInvolved','0').lower() in ('1','true')):continue
        security=tx.findtext('./securityTitle/value','').lower()
        if not re.search(r'\b(common|ordinary)\b',security):continue
        try:traded=iso_day(tx.findtext('./transactionDate/value'))
        except ValueError:continue
        if not traded<=filing<=today:continue
        qty=positive(tx.findtext('./transactionAmounts/transactionShares/value'))
        px=positive(tx.findtext('./transactionAmounts/transactionPricePerShare/value'))
        amount=qty*px
        if not isfinite(amount) or not amount:continue
        txs.append({'transaction_date':str(traded),'shares':qty,'price':px,'amount':amount,
                    'security_title':security[:120]})
    amount=sum(t['amount'] for t in txs)
    if not isfinite(amount) or amount<MIN_PURCHASE:return None
    owners=[]
    for owner in root.findall('./reportingOwner'):
        relation=owner.find('./reportingOwnerRelationship')
        def flag(k):return relation is not None and relation.findtext(k,'0').lower() in ('1','true')
        owners.append({'owner_cik':owner.findtext('./reportingOwnerId/rptOwnerCik','')[:20],
                       'director':flag('isDirector'),'officer':flag('isOfficer'),
                       'ten_percent_owner':flag('isTenPercentOwner'),
                       'officer_title':(relation.findtext('officerTitle','') if relation is not None else '')[:100]})
    return {'id':'form4:'+row['accession'],'symbol':symbol,'issuer_cik':int(cik),'source':'SEC Form 4',
            'title':f'Insider reported purchasing ${amount:,.0f} of {symbol} shares',
            'detail':'Direct non-derivative code P acquisition of common or ordinary shares; public or private purchase.',
            'amount':amount,'amount_kind':'reported_purchase_value','event_date':str(filing),
            'publication_date':str(filing),'publication_precision':'filing_date_only',
            'transaction_dates':sorted({t['transaction_date'] for t in txs}),'transactions':txs[:50],
            'reporting_owners':owners[:20],'observed_at':now.isoformat(),'url':SEC_ROOT+row['path'],
            'caveat':'Code P includes open-market and private purchases. Joint reporting does not multiply transaction dollars. Filing date is not trade date.',
            'provenance':{'provider':'SEC EDGAR','accession':row['accession'],'issuer_mapping':'XML CIK and ticker matched to SEC exchange map'}}


def parse_8k(raw,row,now):
    # Extract only header item metadata; no speculative event sentiment.
    head=raw[:200000].split(b'<DOCUMENT>',1)[0].decode('latin-1')
    items=set()
    for line in head.splitlines():
        if 'ITEM INFORMATION:' in line.upper():
            title=line.split(':',1)[-1].strip().lower().replace("'",'’')
            for key,code in ITEM_TITLES.items():
                if title.startswith(key):items.add(code)
        if re.match(r'\s*<ITEMS?>',line,re.I):
            items.update(re.findall(r'\b[1-9]\.\d{2}\b',line))
    return report_8k(row,now,items)


def report_8k(row,now,items,mapping='SEC index CIK'):
    items=sorted(items&MATERIAL_ITEMS)
    if not items:return None
    # Do not choose a share class when the index CIK is ambiguous.
    if len(row['symbols'])!=1:return None
    symbol=row['symbols'][0]
    return {'id':'8k:'+row['accession'],'symbol':symbol,'issuer_cik':row['issuer_cik'],'source':'SEC 8-K',
            'title':f'{symbol} filed Form 8-K, item '+', '.join(items),
            'detail':'Official filing item metadata; financial impact and direction are not evaluated.',
            'amount':0.,'amount_kind':'not_quantified','event_date':row['filing_date'],
            'publication_date':row['filing_date'],'publication_precision':'filing_date_only',
            'observed_at':now.isoformat(),'url':SEC_ROOT+row['path'],'items':items,'research_only':True,
            'provenance':{'provider':'SEC EDGAR','accession':row['accession'],'issuer_mapping':mapping},
            'caveat':'Material-report category, not a positive catalyst or verified incremental revenue.'}


def recent_weekdays(today):
    return [today-timedelta(days=i) for i in range(8) if (today-timedelta(days=i)).weekday()<5]



def discovery_row(cik,accession,form,filing,issuers,now,method,items=None):
    """Construct only canonical official archive paths and exact CIK mappings."""
    if form not in ('4','8-K') or not isinstance(accession,str) or not re.fullmatch(r'\d{10}-\d{2}-\d{6}',accession):return None
    if type(cik) is not int or cik<=0:return None
    try:d=date.fromisoformat(filing)
    except (TypeError,ValueError):return None
    if not dayof(now)-timedelta(days=7)<=d<=dayof(now):return None
    symbols=sorted(s for s,r in issuers.items() if r['cik']==cik)
    if form=='8-K' and len(symbols)!=1:return None
    return {'accession':accession,'path':f'edgar/data/{cik}/{accession}.txt','form':form,
            'filing_date':str(d),'issuer_cik':cik if symbols else None,'symbols':symbols,
            'discovery_method':method,'submission_items':items if isinstance(items,str) else None}

def submissions_rows(payload,cik,issuers,now):
    if int(payload.get('cik',0))!=cik:raise ValueError('submissions CIK mismatch')
    recent=payload['filings']['recent']
    cols=[recent[k] for k in ('accessionNumber','form','filingDate')]
    if any(not isinstance(c,list) for c in cols) or len({len(c) for c in cols})!=1:
        raise ValueError('malformed submissions arrays')
    items=recent.get('items',[])
    if not isinstance(items,list):items=[]
    rows=[];latest_financial=None
    for i,(acc,form,filing) in enumerate(zip(*cols)):
        if i>=2000:break
        if form in ('10-K','10-K/A','10-Q','10-Q/A'):
            try:
                d=date.fromisoformat(filing)
                if d<=dayof(now) and (latest_financial is None or str(d)>latest_financial):latest_financial=str(d)
            except (TypeError,ValueError):pass
        row=discovery_row(cik,acc,form,filing,issuers,now,'submissions_json',items[i] if i<len(items) else None)
        if row:rows.append(row)
    return rows,latest_financial

def atom_rows(raw,form,issuers,now):
    if not raw or re.search(br'<!DOCTYPE|<!ENTITY',raw,re.I):raise ValueError('invalid Atom document')
    root=ET.fromstring(raw);ns={'a':'http://www.w3.org/2005/Atom'}
    if root.tag!='{http://www.w3.org/2005/Atom}feed':raise ValueError('expected SEC Atom feed')
    rows=[]
    entries=root.findall('a:entry',ns)
    for entry in entries[:100]:
        title=entry.findtext('a:title','',ns)
        if not title.startswith(form+' - '):continue
        ident=entry.findtext('a:id','',ns)
        m=re.fullmatch(r'urn:tag:sec\.gov,2008:accession-number=(\d{10}-\d{2}-\d{6})',ident)
        if not m:continue
        acc=m.group(1)
        links=[l.get('href','') for l in entry.findall('a:link',ns) if l.get('rel','alternate')=='alternate']
        path=None
        for href in links:
            u=urlparse(href)
            if u.scheme not in ('http','https') or u.hostname!='www.sec.gov' or u.username or u.password:continue
            hit=re.fullmatch(r'/Archives/edgar/data/(\d+)/(\d{18})/(\d{10}-\d{2}-\d{6})-index\.html?',u.path,re.I)
            if hit and hit.group(2)==acc.replace('-','') and hit.group(3)==acc:path=hit;break
        if path is None:continue
        summary=unescape(entry.findtext('a:summary','',ns))
        plain=re.sub(r'<[^>]*>',' ',summary)
        filed=re.search(r'\bFiled:\s*(\d{4}-\d{2}-\d{2})\b',plain,re.I)
        if not filed:continue
        row=discovery_row(int(path.group(1)),acc,form,filed.group(1),issuers,now,'latest_filings_atom')
        if row:rows.append(row)
    return rows,len(entries)

def live_discovery(store,client,issuers,now,deadline):
    """Two bounded feeds and four rotating submissions queries per hourly scan.
    Queue discovery is distinct from archive completeness and from evidence.
    A global SEC restriction prevents every request, including other hosts.
    """
    prior=store.get_state(SEC_LIVE_KEY) or {}
    queue={r['accession']:r for r in prior.get('rows',[]) if r.get('filing_date','')>=str(dayof(now)-timedelta(days=7))}
    attempts=dict(prior.get('attempts',{}));finance=dict(prior.get('latest_financial',{}))
    diagnostics={};scan_log=logging.getLogger('uvicorn.error')
    def run(key,url,parse):
        if client.blocked or time.monotonic()>=deadline:return
        previous=attempts.get(key,{})
        interval=3600 if key.startswith('feed:') else 6*3600
        if age(now,previous.get('at'))<interval:return
        attempts[key]={'at':now.isoformat()}
        try:
            rows,extra=parse(client.get(url,MAX_INDEX_BYTES))
            for row in rows:
                old=queue.get(row['accession'])
                # Prefer an exact issuer submissions record over an owner-only
                # feed entry, and preserve original observed time.
                if old is None or (row['discovery_method']=='submissions_json' and old.get('discovery_method')!='submissions_json'):
                    queue[row['accession']]={**row,'discovered_at':(old or {}).get('discovered_at',now.isoformat())}
            diagnostics[key]={'status':'ok','matched':len(rows),**extra}
            scan_log.info('midas_sec_discovery source=%s status=ok matched=%s',key,len(rows))
        except Exception as exc:
            diagnostics[key]={'status':'unavailable',**error(exc)}
            scan_log.warning('midas_sec_discovery source=%s status=unavailable http=%s error=%s',key,status(exc),type(exc).__name__)
        attempts[key]['result']=diagnostics[key]
    for form,url in SEC_FEEDS.items():
        def parse(raw,form=form):
            rows,n=atom_rows(raw,form,issuers,now)
            return rows,{'returned':n}
        run('feed:'+form,url,parse)
    targets=list(dict.fromkeys(issuers[s]['cik'] for s in CONTRACT_TARGETS if s in issuers))
    eligible=[cik for cik in targets if age(now,attempts.get('cik:'+str(cik),{}).get('at'))>=6*3600]
    eligible.sort(key=lambda cik:-age(now,attempts.get('cik:'+str(cik),{}).get('at')))
    for cik in eligible[:MAX_SUBMISSIONS_PER_SCAN]:
        def parse(raw,cik=cik):
            rows,latest=submissions_rows(json.loads(raw),cik,issuers,now)
            if latest:finance[str(cik)]=latest
            return rows,{'latest_financial_filing':latest}
        run('cik:'+str(cik),SEC_SUBMISSIONS.format(cik=cik),parse)
    # Keep newest dates first, stable order for equal dates; no invented rows.
    rows=sorted(queue.values(),key=lambda r:(r['filing_date'],r['accession']),reverse=True)
    overflow=max(0,len(rows)-MAX_LIVE_QUEUE)
    rows=rows[:MAX_LIVE_QUEUE]
    state={'rows':rows,'attempts':attempts,'latest_financial':finance,
           'checked_at':now.isoformat(),'overflow':overflow}
    store.set_state(SEC_LIVE_KEY,state)
    return rows,{'attempted':len(diagnostics),'results':diagnostics,'queued':len(rows),
                 'overflow':overflow,'target_issuers':len(targets),'complete_coverage':False}

def sec_filings(store,client,issuers,now,seen,live=False):
    info={f:{'status':'setup_required' if client is None else 'unavailable','count':0,
             'checked_at':now.isoformat()} for f in ('SEC Form 4','SEC 8-K')}
    if client is None or not issuers:
        for v in info.values():
            access=getattr(client,'access',None)
            v['note']='SEC contact and current issuer map required; no fresh filings admitted.'
            if access:
                v.update(access)
                v['note']='SEC access restricted; retry after '+access['retry_at']+'. No fresh filings admitted.'
        return [],info
    today=dayof(now);indexes=[];failures=[];fetches=0
    deadline=time.monotonic()+MAX_SEC_SECONDS
    live_rows=[];live_info={}
    if live:
        live_rows,live_info=live_discovery(store,client,issuers,now,min(deadline,time.monotonic()+40))
    # Newest index first, then older missing dates. Each successful completed
    # index is cached; refresh current-day index after four hours.
    for d in recent_weekdays(today):
        k=PREFIX+'index:'+str(d)
        cache=store.get_state(k) or {}
        checked=cache.get('checked_at','')
        # Refresh an index at least once after its filing date, since same-day
        # dissemination may be incomplete. Holidays/404s retry less frequently.
        fresh=bool(cache.get('parsed')) and ((d<today and checked[:10]>str(d)) or age(now,checked)<14400)
        cooldown=21600 if d<today and cache.get('last_error',{}).get('http_status')==404 else 3600
        # Live discovery handles intraday; archive index fills earlier gaps.
        if not fresh and (not live or d<today) and fetches<(1 if live else MAX_INDEX_FETCHES) and not client.blocked and time.monotonic()<deadline and age(now,cache.get('attempted_at'))>=cooldown:
            fetches+=1
            url=SEC_ROOT+f'edgar/daily-index/{d.year}/QTR{(d.month-1)//3+1}/master.{d:%Y%m%d}.idx'
            try:
                parsed=parse_index(client.get(url,MAX_INDEX_BYTES),d,issuers)
                previous=cache.get('processed',{})
                cache={'parsed':parsed,'processed':previous,'checked_at':now.isoformat(),'attempted_at':now.isoformat()}
                store.set_state(k,cache)
            except Exception as exc:
                cache['attempted_at']=now.isoformat()
                cache['last_error']=error(exc)
                store.set_state(k,cache)
                failures.append({'date':str(d),**error(exc)})
        if cache.get('parsed'):indexes.append((d,k,cache))
    if live_rows:
        k=PREFIX+'live-queue:processed:v1'
        old=store.get_state(k) or {}
        kept={r['accession'] for r in live_rows}
        indexes.append((today,k,{'parsed':{'rows':live_rows,'index_form4':0,'index_8k':0},'processed':{acc:v for acc,v in old.get('processed',{}).items() if acc in kept}}))
    events=[];counts={'4':0,'8-K':0};errors={'4':0,'8-K':0};attempted={'4':0,'8-K':0}
    owner_attempts=0;mapped_attempts=0
    processed_global={}
    for _,_,cache in indexes:
        for acc,p in cache.get('processed',{}).items():
            old=processed_global.get(acc,{})
            if p.get('done') or not old.get('done') and p.get('attempted_at','')>old.get('attempted_at',''):processed_global[acc]=p
    def pending(c,r):
        return not processed_global.get(r['accession'],{}).get('done') and not (
            ('form4:' if r['form']=='4' else '8k:')+r['accession'] in seen)
    owner_backlog=any(r['form']=='4' and r.get('issuer_cik') is None and pending(c,r)
                      for _,_,c in indexes for r in c['parsed']['rows'])
    mapped_backlog=any(r['form']=='4' and r.get('issuer_cik') is not None and pending(c,r)
                       for _,_,c in indexes for r in c['parsed']['rows'])
    owner_limit=MAX_SEC_OWNER_ONLY if mapped_backlog else MAX_SEC_DOCS
    mapped_limit=MAX_SEC_DOCS-MAX_SEC_OWNER_ONLY if owner_backlog else MAX_SEC_DOCS
    # Oldest available first prevents a high-volume latest index starving older
    # filings. Within an index, unattempted filings precede retries.
    for d,k,cache in sorted(indexes,key=lambda x:(0 if live and 'live-queue:' in x[1] else 1,x[0],x[1])):
        processed=cache.setdefault('processed',{})
        rows=cache['parsed']['rows']
        ordered=sorted(rows,key=lambda row:(processed.get(row['accession'],{}).get('attempts',0),row['accession']))
        changed=False
        for row in ordered:
            accession=row['accession'];form=row['form'];old=processed_global.get(accession,{})
            if not pending(cache,row):continue
            limit=MAX_SEC_DOCS if form=='4' else MAX_8K_DOCS
            if attempted[form]>=limit or client.blocked or time.monotonic()>=deadline:continue
            if age(now,old.get('attempted_at'))<3600:continue
            if form=='4':
                if row.get('issuer_cik') is None:
                    if owner_attempts>=owner_limit:continue
                    owner_attempts+=1
                else:
                    if mapped_attempts>=mapped_limit:continue
                    mapped_attempts+=1
            attempted[form]+=1;changed=True
            try:
                if form=='8-K' and row.get('discovery_method')=='submissions_json' and row.get('submission_items'):
                    event=report_8k(row,now,set(re.findall(r'\b[1-9]\.\d{2}\b',row['submission_items'])),mapping='SEC submissions CIK and item metadata')
                else:
                    raw=client.get(SEC_ROOT+row['path'],MAX_FILING_BYTES)
                    event=parse_purchase(raw,row,issuers,now) if form=='4' else parse_8k(raw,row,now)
                if event and row.get('discovery_method'):
                    event['provenance']['discovery_method']=row['discovery_method']
                if event:events.append(event);counts[form]+=1
                # Save the event together with cursor state so a crash after a
                # parse cannot silently lose it before the scan cache commit.
                processed[accession]={'done':True,'event':event,'attempts':old.get('attempts',0)+1,'attempted_at':now.isoformat()}
            except Exception as exc:
                errors[form]+=1
                processed[accession]={'done':False,'attempts':old.get('attempts',0)+1,'attempted_at':now.isoformat(),**error(exc)}
            processed_global[accession]=processed[accession]
        if changed:store.set_state(k,cache)
    # Re-read the retained successful events; observation times stay original.
    retained={}
    for d,k,cache in indexes:
        for accession,p in cache.get('processed',{}).items():
            event=p.get('event')
            if event and event['id'] not in seen:
                old=retained.get(event['id'])
                if old is None or event['observed_at']<old['observed_at']:retained[event['id']]=event
    archives=[(d,k,c) for d,k,c in indexes if 'live-queue:' not in k]
    for form,source in (('4','SEC Form 4'),('8-K','SEC 8-K')):
        unique={}
        for _,_,c in indexes:
            for r in c['parsed']['rows']:
                if r['form']!=form:continue
                old=unique.get(r['accession'])
                if old is None or old.get('issuer_cik') is None and r.get('issuer_cik') is not None:unique[r['accession']]=r
        matched=sum(r.get('issuer_cik') is not None for r in unique.values())
        queued=len(unique)
        done=sum(not pending(None,r) for r in unique.values())
        total=sum(c['parsed']['index_form4' if form=='4' else 'index_8k'] for _,_,c in archives)
        archive_mapped=len({r['accession'] for _,_,c in archives for r in c['parsed']['rows'] if r['form']==form and r.get('issuer_cik') is not None})
        live_success=any(v.get('status')=='ok' for v in live_info.get('results',{}).values())
        info[source]={'status':'partial' if indexes or live_success else 'unavailable','count':sum(e['source']==source for e in retained.values()),
                      'checked_at':now.isoformat(),'issuer_universe':len(issuers),'index_days':[str(d) for d,_,_ in archives],
                      'index_accessions':total,'mapped_accessions':matched,'queued_accessions':queued,'processed_accessions':done,'pending_accessions':max(0,queued-done),
                      'live_accessions':len({r['accession'] for r in live_rows if r['form']==form}),
                      'unmapped_accessions':max(0,total-archive_mapped),'owner_only_attempted':owner_attempts if form=='4' else 0,
                      'documents_attempted':attempted[form],'documents_failed':errors[form],
                      'index_errors':failures,'live_discovery':live_info,'access_backoff':getattr(client,'access',None),'note':('SEC daily indexes may publish after the close; bounded owner-only XML verification, nonlisted issuers, '
                       'unprocessed filings and missing indexes limit coverage. No same-day completeness claim. '
                       +('Direct common-share code P purchases >=$25k.' if form=='4' else '8-K official item metadata, research only.')
                       +(f' Live discovery: {live_info.get("attempted",0)} source requests, {live_info.get("queued",0)} queued filings; rotating targeted coverage only.' if live else ''))}
    return list(retained.values()),info


def contract_names(issuers,legacy):
    candidates={}
    for s in CONTRACT_TARGETS:
        if s in issuers:candidates[s]=issuers[s]['name']
        elif s in legacy:candidates[s]=legacy[s][0]
    pairs=[(name,s) for s,name in candidates.items()]+[(name,s) for name,s in ALIASES.items() if s in candidates]
    # Same normalized recipient mapped to multiple tickers is ambiguous.
    grouped={}
    for name,s in pairs:grouped.setdefault(normalized(name),[]).append((name,s))
    names={k:v[0][1] for k,v in grouped.items() if len({s for _,s in v})==1}
    queries=sorted({v[0][0] for k,v in grouped.items() if k in names})
    return candidates,names,queries


def defence(value):return str(value or '').strip().lower()==DEFENCE_AGENCY.lower()


def contract_age_allowed(action,agency,today):
    """Recent for a civilian award; newly visible for a defence one. Nothing between."""
    days=(today-action).days
    return 0<=days<=30 or defence(agency) and DEFENCE_DAYS[0]<=days<=DEFENCE_DAYS[1]


def parse_contract(row,names,issuers,legacy,now):
    recipient=row.get('Recipient Name');symbol=names.get(normalized(recipient))
    uid=row.get('generated_internal_id');mod=row.get('Mod');amount=positive(row.get('Transaction Amount'))
    try:action=iso_day(row.get('Action Date'))
    except ValueError:return None
    if not symbol or not uid or mod is None or not contract_age_allowed(action,row.get('Awarding Agency'),dayof(now)) or amount<MIN_CONTRACT:return None
    cik=(issuers.get(symbol) or {}).get('cik') or (legacy.get(symbol) or ('',None))[1]
    # Preserve legacy identity to avoid replaying already processed obligations.
    event_id='transaction:'+str(uid)+':'+str(mod)+':'+str(action)
    return {'id':event_id,'symbol':symbol,'issuer_cik':cik,'source':'USAspending',
            'title':f'{symbol} reported ${amount:,.0f} in federal contract funding',
            'amount':amount,'amount_kind':'positive_transaction_obligation','event_date':str(action),
            'publication_date':None,'publication_precision':'unknown','observed_at':now.isoformat(),
            'url':'https://www.usaspending.gov/award/'+quote(str(uid),safe=''),
            'agency':str(row.get('Awarding Agency') or 'US government')[:150],
            'detail':str(row.get('Transaction Description') or 'Federal contract record')[:500],
            'provenance':{'provider':'USAspending','award_id':str(uid),'contract_number':str(row.get('Award ID') or '')[:80],'modification':str(mod),
                          'recipient_name':str(recipient),'mapping':'exact normalized legal name or reviewed legacy alias'},
            'caveat':'Positive obligation, not total award or necessarily new revenue. '+('Defence awards are published 90 days after the action.' if defence(row.get('Awarding Agency')) else 'Action date is not publication date.')}


def defence_contracts(store,names,issuers,legacy,now):
    """Defence awards on the day they become public, largest first, matched to companies here.

    Each action date is read twice, at least a day apart, because records keep
    arriving. A failed or partial read stays visible in the source status.
    """
    today=dayof(now);state=store.get_state(DEFENCE_KEY) or {'days':{}}
    wanted=[today-timedelta(days=n) for n in range(DEFENCE_DAYS[0],DEFENCE_DAYS[1]+1)]
    days={k:v for k,v in state['days'].items() if k>=str(wanted[-1])}
    due=[d for d in wanted if (r:=days.get(str(d),{})).get('reads',0)<2 and age(now,r.get('attempted_at'))>=(86400 if r.get('reads') else 3600)]
    due.sort(key=lambda d:(days.get(str(d),{}).get('reads',0),d))
    calls=0;errors=[]
    for d in due[:DEFENCE_DAYS_PER_RUN]:
        old=days.get(str(d),{});rows=[];more=False
        try:
            for page in range(1,DEFENCE_PAGES+1):
                payload={'filters':{'award_type_codes':['A','B','C','D'],'time_period':[{'start_date':str(d),'end_date':str(d)}],
                    'agencies':[{'type':'awarding','tier':'toptier','name':DEFENCE_AGENCY}],'award_amounts':[{'lower_bound':MIN_CONTRACT}]},
                    'fields':['Award ID','Mod','Recipient Name','Action Date','Transaction Amount','Awarding Agency','Transaction Description','generated_internal_id'],
                    'limit':100,'page':page,'sort':'Transaction Amount','order':'desc'}
                calls+=1;r=requests.post(USA_URL,json=payload,timeout=(4,15));r.raise_for_status()
                data=r.json()
                if not isinstance(data.get('results'),list):raise ValueError('unexpected contract payload')
                rows.extend(data['results'])
                more=bool(data.get('page_metadata',{}).get('hasNext')) and bool(data['results']) and positive(data['results'][-1].get('Transaction Amount'))>=MIN_CONTRACT
                if not more:break
            prev={e['id']:e for e in old.get('events',[])}
            events=[e for row in rows if (e:=parse_contract({**row,'Awarding Agency':DEFENCE_AGENCY},names,issuers,legacy,now))]
            for e in events:prev.setdefault(e['id'],e)
            days[str(d)]={'events':list(prev.values()),'reads':old.get('reads',0)+1,'attempted_at':now.isoformat(),'truncated':more,'returned_rows':len(rows)}
        except Exception as exc:
            errors.append(error(exc));days[str(d)]={**old,'attempted_at':now.isoformat(),'last_error':error(exc)}
            if status(exc) in (403,429):break
    if due:store.set_state(DEFENCE_KEY,{'days':days})
    return [e for v in days.values() for e in v.get('events',[])],{'defence_days_read':sum(bool(v.get('reads')) for v in days.values()),
        'defence_days_wanted':len(wanted),'defence_truncated_days':sum(bool(v.get('truncated')) for v in days.values()),'defence_calls':calls,'defence_errors':errors}


def contracts(store,issuers,legacy,now):
    companies,names,queries=contract_names(issuers,legacy)
    batches=[queries[i:i+CONTRACT_BATCH] for i in range(0,len(queries),CONTRACT_BATCH)]
    keys=[PREFIX+'contracts:'+identity('|'.join(b)) for b in batches]
    cached=[store.get_state(k) or {} for k in keys]
    work=sorted(range(len(batches)),key=lambda i:(cached[i].get('attempted_at',''),i))
    errors=[];calls=0
    for i in work[:CONTRACT_BATCHES_PER_RUN]:
        old=cached[i]
        if age(now,old.get('attempted_at'))<6*3600:continue
        rows=[];more=False
        try:
            for page in range(1,CONTRACT_PAGES+1):
                payload={'filters':{'award_type_codes':['A','B','C','D'],
                    'time_period':[{'start_date':str(dayof(now)-timedelta(days=30)),'end_date':str(dayof(now))}],
                    'recipient_search_text':batches[i],'award_amounts':[{'lower_bound':MIN_CONTRACT}]},
                    'fields':['Award ID','Mod','Recipient Name','Action Date','Transaction Amount','Awarding Agency','Transaction Description','generated_internal_id'],
                    'limit':100,'page':page,'sort':'Transaction Amount','order':'desc'}
                calls+=1;r=requests.post(USA_URL,json=payload,timeout=(4,10));r.raise_for_status()
                data=r.json()
                if not isinstance(data.get('results'),list):raise ValueError('unexpected contract payload')
                rows.extend(data['results']);more=bool(data.get('page_metadata',{}).get('hasNext'))
                if not more:break
            events=[e for row in rows if (e:=parse_contract(row,names,issuers,legacy,now))]
            prev={e['id']:e for e in old.get('events',[])}
            events=[{**e,'observed_at':prev.get(e['id'],e)['observed_at']} for e in events]
            cached[i]={'events':events,'checked_at':now.isoformat(),'attempted_at':now.isoformat(),
                       'truncated':more,'returned_rows':len(rows),'matched_rows':len(events)}
            store.set_state(keys[i],cached[i])
        except Exception as exc:
            errors.append(error(exc));cached[i]={**old,'attempted_at':now.isoformat(),'last_error':error(exc)}
            store.set_state(keys[i],cached[i])
            if status(exc) in (403,429):break
    # Preserve successful batches during another batch failure. Stale cache
    # never masquerades as current source coverage.
    events={}
    for item in cached:
        if age(now,item.get('checked_at'))>3*86400:continue
        for e in item.get('events',[]):
            if not contract_age_allowed(iso_day(e['event_date']),e.get('agency'),dayof(now)):continue
            old=events.get(e['id'])
            if old is None or e['observed_at']<old['observed_at']:events[e['id']]=e
    covered=sum(age(now,c.get('checked_at'))<=24*3600 for c in cached)
    known={normalized(n):t for n,t in DEFENCE_NAMES.items() if t in issuers or t in legacy}
    held,delayed=defence_contracts(store,{**known,**names},issuers,legacy,now)
    for e in held:events.setdefault(e['id'],e)
    return list(events.values()),{**delayed,'status':'partial' if covered or delayed['defence_days_read'] else 'unavailable','count':len(events),
            'checked_at':now.isoformat(),'target_companies':len(CONTRACT_TARGETS),'mapped_companies':len(companies),
            'batches_total':len(batches),'batches_fresh_24h':covered,'batches_cached':sum(bool(c.get('checked_at')) for c in cached),
            'truncated_batches':sum(bool(c.get('truncated')) for c in cached),'calls':calls,'errors':errors,
            'note':'Defence awards are published 90 days late and are read when they appear. Rotating exact-name contractor search targets. Bounded pagination and delayed source records mean partial coverage; no fuzzy subsidiary attribution.'}


def original_link(value):
    try:
        u=urlparse(value or '')
        if u.scheme=='https' and u.hostname in ('disclosures-clerk.house.gov','efdsearch.senate.gov'):
            return value
    except (ValueError,TypeError):pass
    return None


def congress_event(row,now,provider):
    try:
        if provider=='QuantEngines':
            disclosure=iso_day(row['disclosure_date']);trade=iso_day(row['transaction_date'])
            symbol=ticker(row.get('ticker'));kind=row.get('transaction_type','');asset=row.get('asset_type','')
            amount_range=str(row.get('amount_range',''));member=str(row.get('politician') or 'Member of Congress')
            provider_id=row.get('id');link=original_link(row.get('link') or row.get('source_url'))
        else:
            disclosure=iso_day(row['disclosureDate']);trade=iso_day(row['transactionDate'])
            symbol=ticker(row.get('symbol'));kind=row.get('type','');asset=row.get('assetType','')
            amount_range=str(row.get('amount',''));member=(str(row.get('firstName',''))+' '+str(row.get('lastName',''))).strip()
            link=original_link(row.get('link'));provider_id=identity('|'.join(str(row.get(k,'')) for k in ('link','symbol','transactionDate','disclosureDate','owner','amount','type')))
        if not trade<=disclosure<=dayof(now):return None,None
        if (dayof(now)-disclosure).days>14 or str(kind).strip().lower() not in ('purchase','buy') or str(asset).strip().lower() not in ('stock','equity','common stock') or not valid_ticker(symbol) or not provider_id:return disclosure,None
        amounts=re.findall(r'\$\s*([\d,]+)',amount_range)
        if not amounts:return disclosure,None
        lower=int(amounts[0].replace(',',''))
        if lower<1000:return disclosure,None
        # Cross-provider identity only when original filing link + transaction
        # attributes are available; otherwise keep provider-specific lineage.
        uid='congress:'+str(provider_id)[:150] if provider=='QuantEngines' else 'congress:fmp:'+str(provider_id)
        return disclosure,{'id':uid,'symbol':symbol,'source':'Congressional disclosures',
                'title':f'{member[:120]} reported purchasing {symbol}','amount':lower,'amount_kind':'reported_range_lower_bound',
                'detail':f'Reported range: {amount_range[:80]}; transaction date {trade}. Provider record not checked against original.',
                'event_date':str(disclosure),'publication_date':str(disclosure),'publication_precision':'provider_disclosure_date',
                'transaction_dates':[str(trade)],'disclosure_lag_days':(disclosure-trade).days,
                'observed_at':now.isoformat(),'url':link or ('https://quantengines.com/api-docs' if provider=='QuantEngines' else 'https://site.financialmodelingprep.com/developer/docs'),
                'provenance':{'provider':provider,'provider_record_id':str(provider_id),'original_filing_link':link,
                              'verification':'unverified_provider_record'},
                'caveat':'Research only; reported trade can predate disclosure by weeks; no original-filing verification or commercial-use clearance.',
                'research_only':True}
    except (KeyError,ValueError,TypeError,AttributeError):return None,None


def congressional(now,allow_public_fallback=False):
    rows=[];errors=[];providers=[];truncated=False
    # Page past the first batch; record a stale provider honestly rather than
    # interpreting zero valid purchases as proof of no disclosures.
    try:
        for page in range(3):
            r=requests.get(CONGRESS_URL,params={'limit':100,'skip':page*100},timeout=(4,8));r.raise_for_status()
            payload=r.json();batch=payload.get('trades')
            if not isinstance(batch,list):raise ValueError('unexpected congressional payload')
            rows.extend(('QuantEngines',x) for x in batch if isinstance(x,dict))
            truncated=len(batch)>=100
            if not truncated:break
        providers.append('QuantEngines')
    except Exception as exc:errors.append({'provider':'QuantEngines',**error(exc)})
    parsed=[congress_event(row,now,p) for p,row in rows]
    latest=max((d for d,_ in parsed if d is not None),default=None)
    stale=latest is None or (dayof(now)-latest).days>14
    # Optional, documented independent feed. Never require buying a plan;
    # use only if an operator supplies a permitted FMP key.
    token=os.getenv('MIDAS_FMP_API_KEY','').strip()
    if stale and token:
        for endpoint in ('house-latest','senate-latest'):
            try:
                r=requests.get(FMP_ROOT+endpoint,params={'page':0,'limit':100,'apikey':token},timeout=(4,8));r.raise_for_status()
                batch=r.json()
                if not isinstance(batch,list):raise ValueError('unexpected FMP payload')
                parsed.extend(congress_event(x,now,'FMP') for x in batch if isinstance(x,dict))
                providers.append('FMP '+endpoint)
            except Exception as exc:errors.append({'provider':'FMP '+endpoint,**error(exc)})
        latest=max((d for d,_ in parsed if d is not None),default=None)
    if allow_public_fallback and (latest is None or (dayof(now)-latest).days>14):
        # Documented anonymous research feed; no paid key. Only accept fresh
        # explicit stock records with links to official original disclosures.
        try:
            r=requests.get(CONGRESS_RECENT,params={'days':14,'limit':100,'offset':0},timeout=(8,15))
            r.raise_for_status();payload=r.json()
            if not isinstance(payload,dict) or not isinstance(payload.get('trades'),list):raise ValueError('unexpected public congressional payload')
            batch=payload['trades']
            if len(batch)>100:raise ValueError('public congressional response exceeds page limit')
            updated=datetime.fromisoformat(str(payload['last_updated']).replace('Z','+00:00'))
            if payload.get('data_current') is not True or payload.get('cache_loading') or not 0<=(now-updated).total_seconds()<=12*3600:
                raise ValueError('public congressional cache stale')
            providers.append('CongressInvests')
            for row in batch:
                if not isinstance(row,dict):continue
                link=original_link(row.get('link'))
                if not link or not re.search(r'\[ST\]\s*$',str(row.get('asset','')),re.I):continue
                d,event=congress_event({'disclosure_date':row.get('disclosed'),'transaction_date':row.get('tx_date'),
                    'ticker':row.get('ticker'),'transaction_type':row.get('trade_type'),'asset_type':'Stock',
                    'amount_range':row.get('amount'),'politician':row.get('member'),'link':link,
                    'id':'congressinvests:'+identity('|'.join(str(row.get(k,'')) for k in ('link','member','ticker','tx_date','disclosed','trade_type','amount')))},now,'QuantEngines')
                if event:
                    event['provenance']['provider']='CongressInvests'
                    event['provenance']['provider_record_id']=event['id'].removeprefix('congress:')
                parsed.append((d,event))
            latest=max((d for d,_ in parsed if d is not None),default=None)
            truncated=truncated or bool(payload.get('has_more'))
        except Exception as exc:errors.append({'provider':'CongressInvests',**error(exc)})
    events={e['id']:e for _,e in parsed if e}
    stale=latest is not None and (dayof(now)-latest).days>14
    state='stale' if stale else 'partial' if latest is not None else 'empty' if providers and not parsed else 'unavailable' if not providers else 'invalid'
    return list(events.values()),{'status':state,'count':len(events),'checked_at':now.isoformat(),
           'latest_disclosure':str(latest) if latest else None,'providers':providers,'errors':errors,
           'records_checked':len(parsed),'pagination_truncated':truncated,'fallback_configured':bool(token),
           'note':f'Provider-derived, research only. {len(rows)} primary rows returned, {len(parsed)} records examined, {len(events)} matching purchases; latest valid disclosure {latest or "unknown"}. '+('Provider errors: '+', '.join(x['provider']+' HTTP '+str(x['http_status']) if x.get('http_status') else x['provider']+' '+x['error'] for x in errors)+'. ' if errors else '')+'No inference of absent congressional activity. Independent public fallback is attempted if primary feeds lack fresh records; optional FMP key also supported.'}


def merge_events(old,new,now,seen):
    records={}
    for e in (*old,*new):
        try:
            stamp=datetime.fromisoformat(e['observed_at'])
            if stamp>now or (now-stamp).days>30 or e['id'] in seen:continue
            if not valid_ticker(e['symbol']):continue
            prior=records.get(e['id'])
            if prior is None:records[e['id']]=deepcopy(e)
            else:
                # Preserve first-seen evidence and make changed values explicit
                # rather than mutating a previously observed event.
                if any(prior.get(k)!=e.get(k) for k in ('amount','symbol','event_date')):
                    prior['revision_detected']=True;prior['research_only']=True
        except (KeyError,ValueError,TypeError):continue
    # Oldest observations first; report overflow explicitly rather than hiding it.
    values=sorted(records.values(),key=lambda e:(e['observed_at'],e['id']))
    return values[:MAX_EVENTS],max(0,len(values)-MAX_EVENTS)


def collect(store,now,seen,legacy):
    # Discovery and close share one bounded hourly ingestion lease and cache.
    # Close can use already observed events if a concurrent scan is running.
    key='funds:ingest:v3:'+now.astimezone(NY).strftime('%Y%m%d:%H')
    prior=store.get_state(SCAN_KEY) or {}
    if not store.claim_job(key):
        events,overflow=merge_events(prior.get('events',[]),[],now,seen)
        sources=deepcopy(prior.get('sources',{}))
        if not sources:
            sources={name:{'status':'scan_pending','count':0,'checked_at':None} for name in ('SEC Form 4','SEC 8-K','USAspending','Congressional disclosures')}
        for s in sources.values():
            s['cache_reused']=True
            if s.get('checked_at') and age(now,s.get('checked_at'))>86400:s['status']='stale_cache'
        return events,sources
    client=None
    try:
        if '@' in sec_agent():client=SECClient(sec_agent(),store,now)
        issuers,map_info=issuer_map(store,client,now)
        all_events=[];sources={}
        def attempt(names,fn):
            try:
                events,info=fn();all_events.extend(events)
                if len(names)==1:sources[names[0]]=info
                else:sources.update(info)
            except Exception as exc:
                for name in names:sources[name]={'status':'unavailable','checked_at':now.isoformat(),'count':0,**error(exc)}
        attempt(('SEC Form 4','SEC 8-K'),lambda:sec_filings(store,client,issuers,now,seen,live=True))
        attempt(('USAspending',),lambda:contracts(store,issuers,legacy,now))
        attempt(('Congressional disclosures',),lambda:congressional(now,True))
        events,overflow=merge_events(prior.get('events',[]),all_events,now,seen)
        for source,info in sources.items():
            info['retained_unprocessed']=sum(e['source']==source for e in events)
            info['issuer_map_status']=map_info['status']
            if source.startswith('SEC'):
                info['issuer_map_diagnostic']=map_info
                info['access_backoff']=sec_backoff(store,now)
                if info['access_backoff']:
                    b=info['access_backoff']
                    info['note']=info.get('note','SEC source unavailable.')+' HTTP '+str(b.get('http_status','unknown'))+' at '+str(b.get('host','SEC'))+str(b.get('endpoint',''))+'; SEC access paused until '+b['retry_at']+'.'+(' SEC reason: '+b['reason']+'.' if b.get('reason') else '')+(' Reference: '+b['reference']+'.' if b.get('reference') else '')
            info['buffer_overflow']=overflow
        store.set_state(SCAN_KEY,{'version':VERSION,'events':events,'sources':sources,'checked_at':now.isoformat(),
                                  'issuer_map':map_info,'overflow':overflow})
        store.complete_job(key,'completed',{'counts':{s:v['count'] for s,v in sources.items()},'source_status':{s:v['status'] for s,v in sources.items()},'sec_access_backoff':sec_backoff(store,now),'overflow':overflow})
        return events,sources
    except Exception as exc:
        store.complete_job(key,'failed',error(exc))
        events,_=merge_events(prior.get('events',[]),[],now,seen)
        return events,{s:{**v,'status':'stale_cache','cache_reused':True} for s,v in prior.get('sources',{}).items()}
    finally:
        if client:client.close()


def point_in_time_facts(payload,day):
    from .event_scoring import revenue_from_facts
    facts=payload.get('facts',{}).get('us-gaap',{})
    def latest(tags,annual=False):
        found=[]
        for tag in tags:
            for item in facts.get(tag,{}).get('units',{}).get('USD',[]):
                try:
                    end=iso_day(item['end']);filed=iso_day(item['filed']);v=float(item['val'])
                    if item.get('form') not in ('10-K','10-K/A','10-Q','10-Q/A') or not end<=filed<=day or (day-end).days>550 or not isfinite(v):continue
                    if annual:
                        if item.get('form') not in ('10-K','10-K/A') or not 330<=(end-iso_day(item['start'])).days<=380:continue
                    elif item.get('start'):continue
                    found.append((end,filed,tag,v,item.get('accn')))
                except (KeyError,TypeError,ValueError):continue
        if not found:return None
        end,filed,tag,value,accn=max(found,key=lambda x:(x[0],x[1]))
        return {'value':value,'period_end':str(end),'filed':str(filed),'tag':tag,'accession':accn}
    revenue=latest(('RevenueFromContractWithCustomerExcludingAssessedTax','Revenues','SalesRevenueNet'),True)
    if revenue and revenue['value']<=0:revenue=None
    # Retain existing conservative revenue selector as compatibility check.
    if revenue_from_facts(payload,day) is None:revenue=None
    return {'revenue':revenue,'net_income':latest(('NetIncomeLoss','ProfitLoss'),True),
            'operating_cash_flow':latest(('NetCashProvidedByUsedInOperatingActivities',),True),
            'assets':latest(('Assets',)),'cash':latest(('CashAndCashEquivalentsAtCarryingValue',)),
            'liabilities':latest(('Liabilities',))}


def fundamentals(store,events,legacy,now):
    """Fetch needed issuers; reuse compact facts, invalidate on new financial filing."""
    day=dayof(now);result={};client=None;attempted=0;errors=0
    latest_financial=(store.get_state(SEC_LIVE_KEY) or {}).get('latest_financial',{})
    deadline=time.monotonic()+60
    if '@' in sec_agent():client=SECClient(sec_agent(),store,now)
    try:
        by_symbol={}
        for e in sorted(events,key=lambda e:(-positive(e.get('amount')),e['id'])):
            s=e['symbol'];cik=e.get('issuer_cik') or (legacy.get(s) or ('',None))[1]
            if type(cik) is int and cik>0:by_symbol.setdefault(s,cik)
        for symbol,cik in by_symbol.items():
            key=PREFIX+'facts:'+str(cik)
            cached=store.get_state(key) or {}
            new_filing=latest_financial.get(str(cik),'')>cached.get('asof','')
            interval=86400 if cached.get('last_error') or not (cached.get('facts') or {}).get('revenue') or new_filing else SEC_FACTS_TTL
            if client and not client.blocked and time.monotonic()<deadline and attempted<MAX_FACTS and age(now,cached.get('attempted_at'))>=interval:
                attempted+=1
                try:
                    url=f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json'
                    data=json.loads(client.get(url,MAX_FACT_BYTES))
                    if int(data.get('cik',0))!=cik:raise ValueError('companyfacts CIK mismatch')
                    cached={'facts':point_in_time_facts(data,day),'checked_at':now.isoformat(),
                            'attempted_at':now.isoformat(),'url':url,'asof':str(day)}
                    store.set_state(key,cached)
                except Exception as exc:
                    errors+=1;cached={**cached,'attempted_at':now.isoformat(),'last_error':error(exc)}
                    store.set_state(key,cached)
            if cached.get('facts') and age(now,cached.get('checked_at'))<=30*86400 and cached.get('asof','')<=str(day):
                # Date-filter all facts again on read. No later filing leakage.
                result[symbol]={'issuer_cik':cik,'checked_at':cached['checked_at'],'url':cached['url'],
                    'status':'cached' if age(now,cached['checked_at'])<SEC_FACTS_TTL and not new_filing else 'stale',
                    'facts':{k:v if v and v['filed']<=str(day) and (day-iso_day(v['period_end'])).days<=550 else None for k,v in cached['facts'].items()}}
        return result,{'status':'partial' if client else 'setup_required','requested_issuers':len(by_symbol),
                       'available_issuers':len(result),'attempted':attempted,'errors':errors,'checked_at':now.isoformat(),
                       'note':'Point-in-time compact SEC facts. No later filings; missing facts remain missing.'}
    finally:
        if client:client.close()

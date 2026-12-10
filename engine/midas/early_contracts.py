"""Phase 02: public announcement observations, segregated from frozen fund policies.

Only official public URLs are fetched. No action date becomes a publication
date; earliest observed disclosure is not proof of first market knowledge.
"""
from datetime import datetime,timedelta,timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
from urllib.parse import urlparse,urljoin,urlunparse
from zoneinfo import ZoneInfo
import json
import logging
import os
import re
import time
import xml.etree.ElementTree as ET
import requests

from . import alternative_ingestion as ingest

log=logging.getLogger(__name__)
# Uvicorn configures this logger at INFO in production, unlike the root logger.
scan_log=logging.getLogger('uvicorn.error')
NY=ZoneInfo('America/New_York')
KEY='early-contracts:v1:latest'
DOD='Defense contract announcements'
SAM='SAM.gov award notices'
IR='Issuer press releases'
DOD_RSS='https://www.war.gov/DesktopModules/ArticleCS/RSS.ashx?ContentType=400&Site=945&max=10'
DOD_LIST='https://www.war.gov/News/Contracts/'
SAM_URL='https://api.sam.gov/opportunities/v2/search'
IR_FEEDS={
    'LMT':'https://investors.lockheedmartin.com/rss/news-releases.xml',
    'BA':'https://investors.boeing.com/rss/pressrelease.aspx',
}
LMT_NEWSROOM='https://news.lockheedmartin.com/news-releases?pagetemplate=rss'
MAX_BYTES=2_000_000
MAX_ITEMS=500
MAX_AGE_DAYS=30
MAX_ARTICLES=2
MAX_SAM_PAGES=2
MIN_AMOUNT=1_000_000
ID_PATTERN=r'[A-Z0-9]{6}-?[0-9]{2}-?[A-Z]-?[A-Z0-9]{4,8}'
CONTRACT_RE=re.compile(r'(?<![A-Z0-9])('+ID_PATTERN+r')(?![A-Z0-9])',re.I)
AWARD_RE=re.compile(r'\b(?:was|is|is being|has been)\s+awarded\s+(?:an?\s+)?(?:(?:maximum|estimated)\s+)?\$\s*([\d,]+(?:\.\d{1,2})?)\b',re.I)
MOD_RE=re.compile(r'\bmodification\s*\(([A-Z0-9]{1,12})\)',re.I)
OBLIGATION_RE=re.compile(r'\bfunds\s+in the amount of\s+\$([\d,]+(?:\.\d{1,2})?)\s+(?:will be|were|are being) obligated at (?:the )?time of (?:the )?award\b',re.I)

def identity(*values):
    return sha256(json.dumps(values,separators=(',',':'),sort_keys=True).encode()).hexdigest()[:32]

def contract_number(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9-]{8,40}',value):return None
    return value.replace('-','').upper()

def valid_url(url,hosts):
    try:
        u=urlparse(url)
        return u.scheme=='https' and u.hostname in hosts and u.port in (None,443) and not u.username and not u.password
    except (ValueError,TypeError):return False

def stamp(raw,now):
    """Never infer a timezone or a precise time from a date-only disclosure."""
    if not isinstance(raw,str):return None
    try:
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}',raw):
            day=datetime.fromisoformat(raw).date()
            if now.astimezone(NY).date()-timedelta(days=MAX_AGE_DAYS)<=day<=now.astimezone(NY).date():
                return {'publication_date':raw,'publication_at':None,'publication_precision':'date_only'}
            return None
        try:dt=datetime.fromisoformat(raw.replace('Z','+00:00'))
        except ValueError:dt=parsedate_to_datetime(raw)
        if dt.tzinfo is None or dt.utcoffset() is None:return None
        if not now-timedelta(days=MAX_AGE_DAYS)<=dt<=now:return None
        return {'publication_date':dt.astimezone(NY).date().isoformat(),
                'publication_at':dt.astimezone(timezone.utc).isoformat(),'publication_precision':'provider_timestamp'}
    except (ValueError,TypeError,OverflowError):return None

def sam_stamp(raw,now):
    """SAM documents zone-less YYYY-MM-DD HH:MM:SS; never infer the zone."""
    precise=stamp(raw,now)
    if precise:return precise
    if not isinstance(raw,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?',raw):return None
    try:
        value=datetime.fromisoformat(raw)
        if value.tzinfo is not None:return None
        return stamp(value.date().isoformat(),now)
    except ValueError:return None

def diagnostic(exc):
    """Only fixed labels and numeric status; never expose request URLs or bodies."""
    code=ingest.status(exc) or getattr(exc,'http_status',None)
    if code==401:reason='authentication rejected (HTTP 401)'
    elif code==403:reason='access forbidden (HTTP 403)'
    elif code==429:reason='rate limited (HTTP 429)'
    elif code==400:reason='request rejected (HTTP 400)'
    elif code==404:reason='endpoint or record not found (HTTP 404)'
    elif isinstance(code,int):reason=f'HTTP {code}'
    elif isinstance(exc,requests.exceptions.ConnectTimeout):reason='connection timed out before response'
    elif isinstance(exc,requests.exceptions.ReadTimeout):reason='server response timed out'
    elif isinstance(exc,requests.exceptions.Timeout) or isinstance(exc,TimeoutError):reason='request timed out'
    elif isinstance(exc,requests.exceptions.ConnectionError):reason='network connection failed'
    elif isinstance(exc,(ValueError,ET.ParseError)):reason='unexpected or invalid response format'
    else:reason=type(exc).__name__
    out={'error':type(exc).__name__,'http_status':code,'diagnostic':reason}
    retry=getattr(getattr(exc,'response',None),'headers',{}).get('Retry-After')
    if isinstance(retry,str) and len(retry)<=80:out['retry_after']=retry
    return out

def retry_time(info,now):
    delay=21600 if info.get('http_status')==403 else 3600
    raw=info.get('retry_after','')
    try:
        seconds=int(raw) if raw.isdigit() else int((parsedate_to_datetime(raw)-now).total_seconds())
        delay=max(delay,seconds)
    except (TypeError,ValueError,OverflowError,AttributeError):pass
    try:return now+timedelta(seconds=delay)
    except OverflowError:return datetime.max.replace(tzinfo=timezone.utc)

def transport_failure(exc):
    # TLS verification failures and explicit HTTP denials are not transient
    # timeout cases. Never route around access restrictions.
    return isinstance(exc,(requests.exceptions.Timeout,TimeoutError,requests.exceptions.ConnectionError)) and not isinstance(exc,requests.exceptions.SSLError)

def fetch(url,hosts,params=None,headers=None):
    if not valid_url(url,hosts):raise ValueError('unapproved source URL')
    # Follow at most two ordinary HTTPS redirects within the explicitly allowed
    # source hosts; no redirect at all for credential-bearing query requests.
    host=urlparse(url).hostname
    slow=host in {'www.war.gov','www.defense.gov','investors.lockheedmartin.com','news.lockheedmartin.com','investors.boeing.com','api.sam.gov'}
    timeout=(8,15) if slow else (3,6)
    # This is a bounded background scan, not a dashboard request. Give slow
    # provider TLS and response headers time to arrive; retain byte/read caps.
    for hop in range(3):
        with requests.get(url,params=params,headers=headers,timeout=timeout,stream=True,allow_redirects=False) as r:
            if r.status_code in (301,302,303,307,308):
                target=urljoin(url,r.headers.get('Location',''))
                if params or hop==2 or not valid_url(target,hosts) or urlparse(target).query:
                    raise requests.HTTPError('redirect not permitted',response=r)
                url=target
                continue
            if r.status_code==304:return None,{}
            r.raise_for_status()
            if r.status_code!=200:raise requests.HTTPError('unexpected source response',response=r)
            out=bytearray();deadline=time.monotonic()+(20 if slow else 12)
            for chunk in r.iter_content(65536):
                if time.monotonic()>deadline:raise TimeoutError('source read deadline exceeded')
                out.extend(chunk)
                if len(out)>MAX_BYTES:raise ValueError('source response exceeds byte limit')
            return bytes(out),{k:r.headers[k] for k in ('ETag','Last-Modified') if k in r.headers}
    raise ValueError('redirect limit')

def rss(raw,now,hosts,diagnostics=None):
    if not raw or re.search(br'<!DOCTYPE|<!ENTITY',raw,re.I):raise ValueError('unsafe or empty RSS')
    root=ET.fromstring(raw)
    channel=root.find('channel')
    if channel is None:raise ValueError('expected RSS channel')
    rows=[];items=channel.findall('item')
    if diagnostics is not None:diagnostics.update(feed_returned_items=len(items),feed_items_examined=min(50,len(items)),invalid_or_old_items=0)
    for item in items[:50]:
        link=(item.findtext('link') or '').strip()
        timing=stamp(item.findtext('pubDate'),now)
        title=(item.findtext('title') or '').strip()
        if not timing or not valid_url(link,hosts) or not title:
            if diagnostics is not None:diagnostics['invalid_or_old_items']+=1
            continue
        rows.append({'title':title[:300],'url':link,'description':(item.findtext('description') or '')[:20000],**timing})
    return rows

class ContractPage(HTMLParser):
    """Official list links and explicitly labeled publication metadata only."""
    def __init__(self,base):
        super().__init__(convert_charrefs=True)
        self.base=base;self.links=[];self.published=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='a' and a.get('href'):
            url=urljoin(self.base,a['href'])
            if valid_url(url,{'www.war.gov','www.defense.gov'}) and re.search(r'/news/contracts/(?:contract/)?article/\d+/',urlparse(url).path,re.I):
                self.links.append(url)
        if tag=='meta' and (a.get('property') or a.get('name') or '').lower() in ('article:published_time','datepublished'):
            self.published.append(a.get('content'))
        if tag=='time' and a.get('itemprop')=='datePublished':
            self.published.append(a.get('datetime'))

def official_page(raw,url):
    p=ContractPage(url);p.feed(raw.decode('utf-8',errors='replace'));return p

def defense_articles(now,hosts):
    try:
        raw,_=fetch(DOD_RSS,hosts)
        return rss(raw,now,hosts),'rss',None
    except requests.HTTPError as exc:
        if ingest.status(exc) not in (404,410):raise
        diagnostic=ingest.error(exc)
    except (ValueError,ET.ParseError) as exc:
        diagnostic=ingest.error(exc)
    except (requests.exceptions.ConnectionError,requests.exceptions.Timeout,TimeoutError) as exc:
        if not transport_failure(exc):raise
        diagnostic=ingest.error(exc)
    # A missing, invalid or unreachable RSS endpoint permits the official
    # listing fallback. No fallback after HTTP access denial or rate limit.
    raw,_=fetch(DOD_LIST,hosts)
    page=official_page(raw,DOD_LIST)
    links=list(dict.fromkeys(page.links))[:10]
    if not links:raise ValueError('official list returned no recognized contract links')
    return [{'url':url,'title':'Official defense contract announcement'} for url in links],'official_list',diagnostic

def article_timing(article,raw,now):
    if article.get('publication_date'):
        return article
    page=official_page(raw,article['url'])
    values=[stamp(v,now) for v in page.published if isinstance(v,str)]
    if not values or any(v is None or v!=values[0] for v in values):
        return None
    return {**article,**values[0]}

class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.depth=0;self.parts=[];self.rows=[]
    def handle_starttag(self,tag,attrs):
        if tag=='p':self.depth+=1
    def handle_endtag(self,tag):
        if tag=='p' and self.depth:
            self.depth-=1
            if not self.depth:
                self.rows.append(' '.join(''.join(self.parts).split()));self.parts=[]
    def handle_data(self,data):
        if self.depth:self.parts.append(data)

def paragraphs(raw):
    p=Paragraphs();p.feed(raw.decode('utf-8',errors='replace'));return p.rows

def amount(value):
    if isinstance(value,str):value=value.replace(',','')
    return ingest.positive(value)

def name_map(issuers,legacy):
    _,names,_=ingest.contract_names(issuers,legacy)
    return names

def issuer_id(symbol,issuers,legacy):
    return (issuers.get(symbol) or {}).get('cik') or (legacy.get(symbol) or ('',None))[1]

def base(source,symbol,cik,record_id,title,url,timing,now):
    return {'id':source+':'+identity(record_id),'source':source,'symbol':symbol,'issuer_cik':cik,
            'title':title[:300],'url':url,**timing,'observed_at':now.isoformat(),
            'research_only':True,'first_public_disclosure_verified':False,
            'novelty_status':'unknown','event_date':None,'contract_number':None,
            'modification':None,'amount':None,'amount_kind':'not_quantified',
            'incremental_obligation':None}

def defense_records(article,rows,names,issuers,legacy,now):
    out=[]
    for p in rows:
        # Require a single exact named recipient and one contract identifier.
        # Shared ceilings, corrections, options and unclear award wording are
        # excluded rather than allocated to individual stocks.
        if re.search(r'\b(correction|combined|multiple.award|shared ceiling|previously announced|joint venture)\b',p,re.I):continue
        match=AWARD_RE.search(p)
        if not match:continue
        recipient=p.split(',',1)[0].strip().rstrip('*').strip()
        symbol=names.get(ingest.normalized(recipient))
        if not symbol:continue
        ids={contract_number(x) for x in CONTRACT_RE.findall(p)}
        ids.discard(None)
        if len(ids)!=1:continue
        number=next(iter(ids));value=amount(match.group(1))
        if value<MIN_AMOUNT:continue
        mods={x.upper() for x in MOD_RE.findall(p)}
        if len(mods)>1:continue
        mod=next(iter(mods),None)
        is_mod=bool(re.search(r'\bmodification\b',p,re.I))
        if is_mod and not mod:continue
        obligations=OBLIGATION_RE.findall(p)
        obligation=amount(obligations[0]) if len(obligations)==1 else None
        timing={k:article[k] for k in ('publication_date','publication_at','publication_precision')}
        row=base(DOD,symbol,issuer_id(symbol,issuers,legacy),
                 [article['url'],symbol,number,mod],f'{symbol}: official contract announcement',article['url'],timing,now)
        row.update(contract_number=number,modification=mod,amount=value,
                   amount_kind='announced_modification_value' if is_mod else 'announced_award_value',
                   incremental_obligation=obligation,
                   provenance={'provider':DOD,'recipient_name':recipient,'source_document':article['url'],
                               'contract_number':number,'modification':mod,'paragraph_hash':identity(p),
                               'mapping':'exact reviewed issuer name'},
                   caveat='Announced value is not necessarily obligated funding, incremental revenue or first public disclosure.')
        out.append(row)
    return out

def sam_records(payload,names,issuers,legacy,now):
    rows=payload.get('opportunitiesData')
    if not isinstance(rows,list):raise ValueError('unexpected SAM payload')
    out=[]
    for row in rows[:100]:
        if not isinstance(row,dict) or row.get('type')!='Award Notice':continue
        notice=row.get('noticeId')
        if not isinstance(notice,str) or not re.fullmatch(r'[A-Za-z0-9-]{12,64}',notice):continue
        award=row.get('award') or {}
        if not isinstance(award,dict):continue
        awardee=award.get('awardee') or {}
        if not isinstance(awardee,dict):continue
        name=awardee.get('name')
        symbol=names.get(ingest.normalized(name))
        number=contract_number(award.get('number'));value=amount(award.get('amount'))
        timing=sam_stamp(row.get('postedDate'),now)
        if not symbol or not number or not timing or value<MIN_AMOUNT:continue
        action=None
        try:
            d=ingest.iso_day(award.get('date'))
            if d<=now.astimezone(NY).date():action=str(d)
        except ValueError:pass
        url='https://sam.gov/opp/'+notice+'/view'
        item=base(SAM,symbol,issuer_id(symbol,issuers,legacy),notice,
                  f'{symbol}: SAM.gov award notice',url,timing,now)
        item.update(contract_number=number,amount=value,amount_kind='announced_award_value',event_date=action,
                    provenance={'provider':SAM,'notice_id':notice,'contract_number':number,
                                'recipient_name':name,'mapping':'exact reviewed issuer name'},
                    caveat='Posted date belongs to the returned notice version. Award amount is not an obligation; prior versions and first public release are unverified.')
        out.append(item)
    return out

def ir_records(items,symbol,cik,now):
    out=[]
    for item in items:
        title=item['title'];desc=item.get('description','')
        if not re.search(r'\b(contract|award|order|agreement|selected)\b',title,re.I):continue
        ids={contract_number(x) for x in CONTRACT_RE.findall(title+' '+desc)}
        ids.discard(None)
        timing={k:item[k] for k in ('publication_date','publication_at','publication_precision')}
        row=base(IR,symbol,cik,[symbol,item['url']],title,item['url'],timing,now)
        row['contract_number']=next(iter(ids)) if len(ids)==1 else None
        row['provenance']={'provider':IR,'mapping':'issuer-owned RSS feed','contract_id_count':len(ids)}
        row['caveat']='Issuer press release metadata only. Exact contract ID required for linkage; title alone is not proof of a new award.'
        out.append(row)
    return out

def merge(old,new,now):
    """Keep first-observed content immutable, record conflicting revisions."""
    rows={}
    for item in [*old,*new]:
        if ingest.age(now,item.get('observed_at'))>MAX_AGE_DAYS*86400:continue
        key=item['id']
        prior=rows.get(key)
        if prior is None:rows[key]=dict(item);continue
        if any(prior.get(k)!=item.get(k) for k in ('amount','contract_number','publication_at','publication_date','incremental_obligation','modification','title')):
            prior['revision_detected']=True
            prior['last_revision_observed_at']=item['observed_at']
            prior['research_only']=True
    ordered=sorted(rows.values(),key=lambda x:(x['observed_at'],x['id']),reverse=True)
    return ordered[:MAX_ITEMS],max(0,len(ordered)-MAX_ITEMS)

def link_evidence(observations,transactions):
    """Exact issuer + PIID links are award-level, never transaction equivalence."""
    groups={}
    for row in observations:
        number=row.get('contract_number')
        if number and row.get('symbol'):
            groups.setdefault((row['symbol'],number),[]).append(row)
    out=[]
    for (symbol,number),rows in sorted(groups.items()):
        matching=[];seen=set()
        for tx in transactions:
            p=tx.get('provenance') or {}
            if tx.get('source')!='USAspending' or tx.get('symbol')!=symbol or contract_number(p.get('contract_number'))!=number:continue
            if tx.get('id') in seen or not tx.get('id'):continue
            seen.add(tx['id'])
            matching.append({'event_id':tx['id'],'modification':p.get('modification'),'action_date':tx.get('event_date'),
                             'obligation':tx.get('amount'),'observed_at':tx.get('observed_at')})
        # Never combine sums across disclosure versions, modifications or sources.
        times=[r['publication_at'] for r in rows if r.get('publication_at')]
        dates=[r['publication_date'] for r in rows if r.get('publication_date')]
        out.append({'symbol':symbol,'contract_number':number,'observation_ids':sorted(r['id'] for r in rows),
                    'sources':sorted({r['source'] for r in rows}),'earliest_reported_date':min(dates,default=None),
                    'earliest_reported_timestamp':min(times,default=None),
                    'first_discovered_at':min(r['observed_at'] for r in rows),
                    'first_public_disclosure_verified':False,
                    'linkage':'award-level exact issuer and contract identifier; modification equivalence unverified',
                    'verification_transactions':matching[:20],'research_only':True})
    return out[:MAX_ITEMS]

def scan(store,now,legacy,clock=lambda:datetime.now(timezone.utc)):
    """Bounded independent lease: defense every half hour, IR hourly, SAM twice daily."""
    local=now.astimezone(NY)
    if local.weekday()>=5 or not 7<=local.hour<23:return {'status':'outside_window'}
    slot=now.astimezone(timezone.utc).strftime('%Y%m%d:%H')+('00' if now.minute<30 else '30')
    key='funds:early-disclosure:v1:'+slot
    if not store.claim_job(key):return {'status':'already_running_or_complete'}
    prior=store.get_state(KEY) or {}
    sources=dict(prior.get('sources',{}));meta=dict(prior.get('meta',{}));new=[]
    cache=store.get_state(ingest.MAP_KEY) or {}
    issuers=cache.get('issuers',{}) if ingest.age(now,cache.get('checked_at'))<=30*86400 else {}
    names=name_map(issuers,legacy)
    def current():return max(now,clock())
    def run(source,fn,interval):
        prev=meta.get(source,{})
        if ingest.age(now,prev.get('attempted_at'))<interval:return
        try:
            if datetime.fromisoformat(prev.get('retry_at',''))>now:return
        except (TypeError,ValueError):pass
        meta[source]={**prev,'attempted_at':now.isoformat()}
        meta[source].pop('retry_at',None)
        try:
            rows,detail=fn(prev)
            new.extend(rows)
            sources[source]={'status':detail.pop('status','partial'),'count':len(rows),
                             'checked_at':current().isoformat(),**detail}
            if detail.get('http_status') in (403,429):
                meta[source]['retry_at']=retry_time(detail,current()).isoformat()
                sources[source]['retry_at']=meta[source]['retry_at']
            scan_log.info('midas_source_probe source=%s status=%s http=%s returned=%s matched=%s detail=%s',source,sources[source]['status'],detail.get('http_status'),detail.get('returned_records',detail.get('feed_returned_items',detail.get('feed_items'))),len(rows),detail.get('diagnostic','none'))
        except Exception as exc:
            # Never serialize exception messages: SAM query URL contains a key.
            info=diagnostic(exc);code=info['http_status']
            if code in (403,429):
                retry=retry_time(info,current())
                meta[source]['retry_at']=retry.isoformat()
                info['retry_at']=retry.isoformat()
            sources[source]={'status':'unavailable','count':0,'checked_at':current().isoformat(),
                             **info,'note':'Source unavailable: '+info['diagnostic']+'. No inference of absent disclosures.'}
            log.warning('midas_source_probe source=%s status=unavailable http=%s detail=%s',source,code,info['diagnostic'])
    def dod(prev):
        hosts={'www.war.gov','www.defense.gov'}
        articles,mode,feed_error=defense_articles(current(),hosts)
        done=dict(prev.get('articles',{}));rows=[];errors=0;processed=0
        candidates=[a for a in articles if re.search(r'/news/contracts/(?:contract/)?article/\d+/',urlparse(a['url']).path,re.I)]
        unknown_timing=0;article_failures=[];parsed_articles=0;paragraph_count=0
        # Revisit recent documents at most once per day for corrections.
        for a in candidates:
            if processed>=MAX_ARTICLES:break
            if ingest.age(current(),done.get(a['url']))<86400:continue
            processed+=1
            try:
                raw,_=fetch(a['url'],hosts)
                timed=article_timing(a,raw,current())
                if timed is None:unknown_timing+=1
                else:
                    parts=paragraphs(raw);paragraph_count+=len(parts)
                    if not parts:raise ValueError('article has no recognized paragraphs')
                    rows.extend(defense_records(timed,parts,names,issuers,legacy,current()));parsed_articles+=1
                done[a['url']]=current().isoformat()
            except Exception as exc:
                errors+=1;article_failures.append(diagnostic(exc))
                if article_failures[-1]['http_status'] in (403,429):break
        meta[DOD]['articles']={a['url']:done[a['url']] for a in candidates if a['url'] in done}
        failure=article_failures[-1] if article_failures else {}
        blocked=next((x for x in article_failures if x['http_status'] in (403,429)),None)
        if blocked:failure=blocked
        note=f'{len(candidates)} official article links, {parsed_articles} parsed, {paragraph_count} paragraphs, {unknown_timing} missing publication dates, {len(rows)} matching awards.'
        if failure:note+=' Article failure: '+failure['diagnostic']+'.'
        return rows,{'status':'unavailable' if blocked or (processed and errors==processed) else 'partial' if candidates else 'empty','feed_items':len(candidates),
                     'articles_attempted':processed,'article_errors':errors,'article_failure_details':article_failures,'unknown_article_timing':unknown_timing,
                     'collection_mode':mode,'feed_error':feed_error,**failure,
                     'note':note+' Exact recipients only; joint awards and corrections excluded.'}
    def sam(prev):
        token=os.getenv('MIDAS_SAM_API_KEY','').strip()
        if not token:return [],{'status':'setup_required','note':'Optional SAM.gov public API key required; no paid plan assumed.'}
        results=[];pages=0;total=None;returned=0;last_code=200;truncated=False
        day=current().astimezone(NY).date()
        for page in range(MAX_SAM_PAGES):
            params={'api_key':token,'ptype':'a','postedFrom':(day-timedelta(days=2)).strftime('%m/%d/%Y'),
                    'postedTo':day.strftime('%m/%d/%Y'),'limit':100,'offset':page}
            try:raw,_=fetch(SAM_URL,{'api.sam.gov'},params=params)
            except requests.HTTPError as exc:
                if ingest.status(exc)!=404:raise
                # GSA documents 404 as no data on this exact search endpoint.
                # Preserve already retrieved pages; do not call it a network failure.
                last_code=404
                break
            payload=json.loads(raw);pages+=1
            if not isinstance(payload,dict):raise ValueError('unexpected SAM payload')
            total=payload.get('totalRecords')
            if total==0 and payload.get('opportunitiesData') is None:payload['opportunitiesData']=[]
            results.extend(sam_records(payload,names,issuers,legacy,current()))
            returned+=len(payload['opportunitiesData'])
            if len(payload['opportunitiesData'])<100:break
        truncated=bool(type(total) is int and total>returned)
        return results,{'status':'partial' if returned else 'empty','http_status':last_code,'pages':pages,'returned_records':returned,
                        'total_records':total if type(total) is int else None,'pagination_truncated':truncated,
                        'note':f'SAM search HTTP {last_code}: {returned} award notices returned, {len(results)} exact issuer matches. Latest notice versions; bounded pages and unknown first publication.'}
    try:
        run(DOD,dod,1800)
        run(SAM,sam,43200)
        for symbol,url in IR_FEEDS.items():
            source=IR+' '+symbol
            def ir(prev,symbol=symbol,url=url):
                host=urlparse(url).hostname
                hosts={host,'news.lockheedmartin.com','www.lockheedmartin.com'} if symbol=='LMT' else {host,'boeing.mediaroom.com','www.boeing.com'}
                stats={};mode='investor_rss';prior_failure=None
                try:
                    raw,_=fetch(url,{host})
                    items=rss(raw,current(),hosts,stats)
                except (requests.HTTPError,ValueError,ET.ParseError,requests.exceptions.ConnectionError,requests.exceptions.Timeout,TimeoutError) as exc:
                    # The issuer separately publishes an official all-news RSS
                    # feed. Try it only on missing/malformed feed or transport
                    # failure, never after a 401/403/429 or other HTTP denial.
                    if symbol!='LMT' or not (transport_failure(exc) or isinstance(exc,(ValueError,ET.ParseError)) or ingest.status(exc) in (404,410)):raise
                    prior_failure=diagnostic(exc);mode='official_newsroom_rss'
                    raw,_=fetch(LMT_NEWSROOM,{'news.lockheedmartin.com'})
                    stats={}
                    items=rss(raw,current(),hosts,stats)
                rows=ir_records(items,symbol,issuer_id(symbol,issuers,legacy),current())
                return rows,{'status':'partial' if items else 'empty','http_status':200,'feed_items':len(items),**stats,
                            'collection_mode':mode,'primary_failure':prior_failure,
                            'note':f'HTTP 200 via {mode}: {stats["feed_returned_items"]} feed items, {len(items)} recent usable items, {len(rows)} contract-related matches. Metadata only.'}
            run(source,ir,3600)
        records,overflow=merge(prior.get('observations',[]),new,current())
        store.set_state(KEY,{'version':'early-contracts-v1','observations':records,'sources':sources,
                             'meta':meta,'checked_at':current().isoformat(),'overflow':overflow})
        result={'status':'completed','observations':len(records),'source_status':{s:v['status'] for s,v in sources.items()},'overflow':overflow}
        store.complete_job(key,'completed',result)
        scan_log.info('midas_early_disclosure status=completed observations=%s sources=%s',len(records),result['source_status'])
        return result
    except Exception as exc:
        store.complete_job(key,'failed',{'error_type':type(exc).__name__})
        return {'status':'failed','error_type':type(exc).__name__}

def presentation(store,transactions):
    state=store.get_state(KEY) or {}
    rows=state.get('observations',[])
    return {'status':'recorded' if state else 'not_collected','checked_at':state.get('checked_at'),
            'sources':state.get('sources',{}),'observation_count':len(rows),'observations':rows[:100],
            'award_groups':link_evidence(rows,transactions)[:100],'overflow':state.get('overflow',0),
            'research_only':True,'first_public_disclosure_verified':False}

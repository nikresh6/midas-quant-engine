"""Bounded retrospective EDGAR event-study sample, segregated from live ledgers.

Historical publication availability is reconstructed using the official filing
date with a full session buffer. Current issuer map and revised adjusted bars
introduce survivorship/vintage limitations. No retrospective record is ever
written to a prospective registry, and no historical fit can promote a model.
"""
from datetime import date,datetime,timedelta,timezone
from hashlib import sha256
from math import isfinite,sqrt
from statistics import median,stdev
from zoneinfo import ZoneInfo
import json
import time
from . import alternative_ingestion as ingest, alternative_alpha as alpha

NY=ZoneInfo('America/New_York')
VERSION='alt-history-v1'
PLAN_KEY='alt-history:v1:plan'
SUMMARY_KEY='alt-history:v1:summary'
ROW_PREFIX='alt-history:v1:day:'
HORIZONS=(1,5,10,20)
COST=.001
SAMPLE_DOCS=16
MAX_FACTS=6
LOOKBACK_MONTHS=36
MAX_SECONDS=100


def sample_days(now):
    """Two predetermined weekdays per month, not selected by market outcomes."""
    today=now.astimezone(NY).date()
    last=today.replace(day=1)
    year,month=last.year,last.month
    dates=[]
    for offset in range(1,LOOKBACK_MONTHS+1):
        total=year*12+month-1-offset
        y,m=divmod(total,12);m+=1
        first=date(y,m,1)
        tuesday=first+timedelta(days=(1-first.weekday())%7)
        for d in (tuesday+timedelta(days=7),tuesday+timedelta(days=21)):
            if d<=today-timedelta(days=45):dates.append(str(d))
    return sorted(dates)


def sample_rows(index,day):
    rows=[r for r in index['rows'] if r['form']=='4']
    # Stable pseudorandom accession sample; do not prioritize positive events,
    # larger purchases, ticker winners or mapped rows.
    return sorted(rows,key=lambda r:sha256((str(day)+'|'+r['accession']).encode()).hexdigest())[:SAMPLE_DOCS]


def initialize(store,now):
    plan=store.get_state(PLAN_KEY)
    if plan is None:
        dates=sample_days(now)
        # Chronological, predeclared folds, diagnostic only; no model fitting.
        a,b=int(len(dates)*.6),int(len(dates)*.8)
        plan={'version':VERSION,'created_at':now.isoformat(),'dates':dates,
              'folds':{d:'development' if i<a else 'validation' if i<b else 'historical_test'
                       for i,d in enumerate(dates)},
              'sample_documents_per_day':SAMPLE_DOCS,'policy':alpha.policy_summary(),
              'research_only':True}
        store.state_once(PLAN_KEY,plan)
        plan=store.get_state(PLAN_KEY)
    return plan


def valid(v):return type(v) in (int,float) and isfinite(v) and v>0


def bars_map(result,symbols):
    if result.get('next_page_token'):raise ValueError('incomplete historical price response')
    out={}
    for s,rows in result.get('bars',{}).items():
        if s not in symbols:continue
        mapped={}
        for b in rows:
            d=b.get('t','')[:10]
            if d in mapped:raise ValueError('duplicate historical bar')
            if d and valid(b.get('c')) and valid(b.get('o')):mapped[d]=b
        out[s]=mapped
    return out


def price_context(bars,spy,sessions,decision):
    """Only decision-close or earlier marks enter features, all exact sessions."""
    prior=[s for s in sessions if s<=decision][-20:]
    if len(prior)!=20 or any(s not in bars for s in prior):return {},None
    p=[bars[s]['c'] for s in prior]
    returns=[b/a-1 for a,b in zip(p,p[1:])]
    turnover=[bars[s]['c']*bars[s]['v'] for s in prior if valid(bars[s].get('v'))]
    dollar=median(turnover) if len(turnover)==20 else None
    move=p[-1]/p[-6]-1
    result={'asof':decision,'feed':'IEX adjusted historical vintage','close':p[-1],
            'annualized_volatility_20':stdev(returns)*sqrt(252),
            'median_daily_dollar_volume_20':dollar,
            'liquidity_proxy_passed':bool(dollar is not None and dollar>=250000 and p[-1]>=2)}
    if prior[-6] in spy and prior[-1] in spy:
        result['relative_five_session_move']=move-(spy[prior[-1]]['c']/spy[prior[-6]]['c']-1)
    return result,move


def outcome(bars,spy,sessions,decision,h):
    later=[s for s in sessions if s>decision]
    if len(later)<h:return None
    first,last=later[0],later[h-1]
    try:
        o,c,bo,bc=bars[first]['o'],bars[last]['c'],spy[first]['o'],spy[last]['c']
        if not all(valid(v) for v in (o,c,bo,bc)):return None
        # Require every exchange session in the interval; no missing price
        # or delisting substitution. Omitted outcomes are counted explicitly.
        if any(s not in bars or s not in spy for s in later[:h]):return None
        earned=c*(1-COST)/(o*(1+COST))-1
        benchmark=bc*(1-COST)/(bo*(1+COST))-1
        return {'entry_session':first,'exit_session':last,'net_return':earned,
                'benchmark_return':benchmark,'excess_return':earned-benchmark}
    except (KeyError,TypeError,ValueError):return None


def study(events,bars,sessions,filing_day,now,fold,facts=None,earlier=()):
    """Fixed source model, first session strictly after filing is decision."""
    after=[d for d in sessions if d>filing_day]
    if not after:return []
    decision=after[0]
    if decision>=str(now.astimezone(NY).date()):return []
    day=date.fromisoformat(decision)
    spy=bars.get('SPY',{});results=[]
    for source in events:
        if source.get('source')!='SEC Form 4' or source.get('publication_date')!=filing_day or not alpha.official(source):continue
        event={**source}
        # Archive retrieval timestamp remains actual, never backdated. This is
        # a hypothetical availability/decision date, not a live observation.
        event['fundamentals']=(facts or {}).get(event['symbol'],{})
        marks=bars.get(event['symbol'],{})
        ctx,move=price_context(marks,spy,sessions,decision)
        event['market_context']=ctx
        event['expanded_universe_eligible']=bool(ctx.get('liquidity_proxy_passed'))
        score=alpha.assessment(event,day,now,[*earlier,*events],move,historical=True)
        returns={str(h):outcome(marks,spy,sessions,decision,h) for h in HORIZONS}
        results.append({'event_id':event['id'],'symbol':event['symbol'],'source':event['source'],
                        'filing_date':filing_day,'hypothetical_decision_session':decision,
                        'retrieved_at':source['observed_at'],'fold':fold,'assessment':score,
                        'publication_policy':'filing date, buffer until next exchange close; entry following open',
                        'outcomes':returns,'historical_only':True,'prospective':False})
    return results


def summarize(plan,days):
    cohorts={}
    for fold in ('all','development','validation','historical_test'):
        events=[r for d in days for r in d.get('results',[]) if fold=='all' or r['fold']==fold]
        cohort={'events':len(events),'qualified':sum(bool(r['assessment']['qualified']) for r in events),'horizons':{}}
        for h in HORIZONS:
            key=str(h);valid_rows=[r for r in events if r['outcomes'].get(key) is not None]
            groups={}
            for r in valid_rows:
                # One average per sampled decision date reduces overweighting
                # simultaneous disclosures. This is not an independence claim.
                if r['assessment']['qualified']:
                    groups.setdefault(r['hypothetical_decision_session'],[]).append(r['outcomes'][key])
            excess=[sum(o['excess_return'] for o in g)/len(g) for g in groups.values()]
            avg=lambda key:sum(sum(o[key] for o in g)/len(g) for g in groups.values())/len(groups) if groups else None
            def compare_group(rows):
                grouped={}
                for r in rows:
                    grouped.setdefault(r['hypothetical_decision_session'],[]).append(r['outcomes'][key]['excess_return'])
                means=[sum(v)/len(v) for v in grouped.values()]
                return {'events':len(rows),'distinct_decision_dates':len(means),
                        'mean_excess_return':sum(means)/len(means) if means else None}
            bands={}
            for name,lo,hi in (('0-54',0,55),('55-74',55,75),('75-100',75,101)):
                bands[name]=compare_group([r for r in valid_rows if r['assessment']['opportunity_score'] is not None
                    and lo<=r['assessment']['opportunity_score']<hi])
            cohort['horizons'][key]={'resolved_events':len(valid_rows),'unresolved_events':len(events)-len(valid_rows),
                'all_resolved':compare_group(valid_rows),
                'nonqualified_resolved':compare_group([r for r in valid_rows if not r['assessment']['qualified']]),
                'opportunity_bands':bands,
                'qualified_resolved':sum(map(len,groups.values())),'distinct_decision_dates':len(groups),
                'mean_net_return':avg('net_return'),'mean_benchmark_return':avg('benchmark_return'),
                'mean_excess_return':avg('excess_return'),
                'positive_excess_date_fraction':sum(x>0 for x in excess)/len(excess) if excess else None}
        cohorts[fold]=cohort
    return {'version':VERSION,'status':'sample_complete' if len(days)==len(plan['dates']) else 'collecting',
            'planned_dates':len(plan['dates']),'completed_dates':len(days),
            'partial_dates':sum(d.get('status')!='complete' for d in days),
            'sampled_filings':sum(d.get('sampled_filings',0) for d in days),
            'processed_filings':sum(d.get('processed_filings',0) for d in days),
            'cohorts':cohorts,'research_only':True,'validated_alpha':False,'prospective_observations':0,
            'source_coverage':{'SEC Form 4':'bounded deterministic sample of archived daily indexes',
                 'USAspending':'historical public release timestamps unavailable; action date cannot substitute',
                 'Congressional disclosures':'original verified point-in-time dataset unavailable',
                 'SEC 8-K':'metadata alone has no validated positive direction'},
            'limitations':['Current issuer map induces survivorship and ticker-history bias.',
              'Current adjusted historical price vintage is not independently point-in-time verified.',
              'Sampled accessions and missing/delisted price histories can bias returns.',
              'No training or tuning performed; chronological folds are previously accessible historical data.',
              'Multi-session event returns overlap; no statistical significance or promotion claim.']}


def run_step(store,broker,now):
    """One bounded sampled date per day, with a resumable filing cursor.

    Only called after close research; separate state keys and job lease.
    """
    if '@' not in ingest.sec_agent():return {'status':'setup_required'}
    access=ingest.sec_backoff(store,now)
    if access:return {'status':'source_deferred','reason':'SEC access cooldown',**access}
    issuer_cache=store.get_state(ingest.MAP_KEY) or {}
    issuers=issuer_cache.get('issuers') or {}
    if not issuers or ingest.age(now,issuer_cache.get('checked_at'))>30*86400:return {'status':'issuer_map_unavailable'}
    plan=initialize(store,now)
    rows=store.state_prefix(ROW_PREFIX,limit=1000)
    done={r['filing_date'] for r in rows}
    todo=[d for d in plan['dates'] if d not in done]
    if not todo:
        summary=summarize(plan,rows);store.set_state(SUMMARY_KEY,summary)
        return {'status':'sample_complete'}
    key='funds:archive:v1:'+str(now.astimezone(NY).date())
    if not store.claim_job(key):return {'status':'already_running_or_complete'}
    filing=todo[0];day=date.fromisoformat(filing)
    progress_key='alt-history:v1:progress:'+filing
    progress=store.get_state(progress_key) or {}
    client=None
    deadline=time.monotonic()+MAX_SECONDS
    try:
        client=ingest.SECClient(ingest.sec_agent(),store,now)
        if 'sample' not in progress:
            try:index=ingest.historical_index(client,day,issuers)
            except Exception as exc:
                code=ingest.status(exc)
                # Access restrictions/transient transport errors must not consume
                # missing-index attempts or permanently exclude a filing day.
                attempts=progress.get('index_attempts',0)+int(code==404 and progress.get('last_missing_date')!=str(now.astimezone(NY).date()))
                store.set_state(progress_key,{**progress,'index_attempts':attempts,
                    'last_missing_date':str(now.astimezone(NY).date()) if code==404 else progress.get('last_missing_date'),
                    'last_error':ingest.error(exc),'last_attempt_at':now.isoformat()})
                if attempts>=3 and code==404:
                    saved={'version':VERSION,'filing_date':filing,'status':'index_unavailable','sampled_filings':0,
                           'processed_filings':0,'results':[],'retrieved_at':now.isoformat()}
                    store.state_once(ROW_PREFIX+filing,saved)
                    store.set_state(SUMMARY_KEY,summarize(plan,[*rows,saved]))
                    store.complete_job(key,'completed',{'status':'index_unavailable'})
                    return {'status':'index_unavailable'}
                raise
            progress={'sample':sample_rows(index,day),'index_form4':index['index_form4'],'processed':{}}
            store.set_state(progress_key,progress)
        processed=progress['processed']
        for row in progress['sample']:
            acc=row['accession'];old=processed.get(acc,{})
            if old.get('done') or old.get('attempts',0)>=3:continue
            if client.blocked or time.monotonic()>=deadline:break
            try:
                raw=client.get(ingest.SEC_ROOT+row['path'],ingest.MAX_FILING_BYTES)
                event=ingest.parse_purchase(raw,row,issuers,now)
                processed[acc]={'done':True,'event':event,'attempts':old.get('attempts',0)+1}
            except Exception as exc:
                # Only confirmed missing documents or invalid content consume terminal attempts.
                permanent=ingest.status(exc)==404 or isinstance(exc,(ValueError,TypeError))
                processed[acc]={'done':False,'attempts':old.get('attempts',0)+int(permanent),**ingest.error(exc)}
            store.set_state(progress_key,progress)
        if any(not processed.get(r['accession'],{}).get('done') and processed.get(r['accession'],{}).get('attempts',0)<3 for r in progress['sample']):
            store.complete_job(key,'completed',{'status':'cursor_pending','filing_date':filing})
            return {'status':'cursor_pending','filing_date':filing}
        events=[p['event'] for p in processed.values() if p.get('event')]
        results=[];facts={}
        if events:
            start=day-timedelta(days=40);end=day+timedelta(days=40)
            cal=broker.get('/v2/calendar',params={'start':str(start),'end':str(end)})
            sessions=sorted({r['date'] for r in cal if str(start)<=r['date']<=str(end)})
            after=[d for d in sessions if d>filing]
            if not after or len(after)<21:raise ValueError('historical calendar incomplete')
            decision=date.fromisoformat(after[0])
            symbols=sorted({'SPY'}|{e['symbol'] for e in events})
            prices={}
            # Bound page size; each request is independent.
            for i in range(0,len(symbols),10):
                batch=symbols[i:i+10]
                data=broker.get('/v2/stocks/bars',data=True,params={'symbols':','.join(batch),
                    'timeframe':'1Day','start':str(start)+'T00:00:00Z','end':str(end)+'T23:59:59Z',
                    'adjustment':'all','feed':'iex','limit':1000,'sort':'asc'})
                prices.update(bars_map(data,batch))
            for event in sorted(events,key=lambda e:e['id'])[:MAX_FACTS]:
                if client.blocked or time.monotonic()>=deadline:break
                s=event['symbol'];cik=event['issuer_cik']
                if s in facts:continue
                try:
                    url=f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json'
                    data=json.loads(client.get(url,ingest.MAX_FACT_BYTES))
                    if int(data.get('cik',0))!=cik:continue
                    # Date-only filing information: use facts filed no later
                    # than previous calendar day, not possibly after the close.
                    facts[s]={'facts':ingest.point_in_time_facts(data,decision-timedelta(days=1)),'url':url}
                except Exception:continue
            earlier=[e for r in rows if 0<(day-date.fromisoformat(r['filing_date'])).days<=14 for e in r.get('events',[])]
            results=study(events,prices,sessions,filing,now,plan['folds'][filing],facts,earlier)
        saved={'version':VERSION,'filing_date':filing,'status':'complete' if all(processed.get(r['accession'],{}).get('done') for r in progress['sample']) else 'partial',
               'sampled_filings':len(progress['sample']),'processed_filings':sum(bool(p.get('done')) for p in processed.values()),
               'index_form4':progress['index_form4'],'events':events,'results':results,'retrieved_at':now.isoformat(),
               'financial_issuers_available':len(facts)}
        store.state_once(ROW_PREFIX+filing,saved)
        summary=summarize(plan,[*rows,saved]);store.set_state(SUMMARY_KEY,summary)
        store.complete_job(key,'completed',{'status':saved['status'],'filing_date':filing,'events':len(results)})
        return {'status':saved['status'],'filing_date':filing,'events':len(results)}
    except Exception as exc:
        diagnostic={**ingest.error(exc),'filing_date':filing,'access_backoff':ingest.sec_backoff(store,now)}
        store.complete_job(key,'failed',diagnostic)
        ingest.log.warning('midas_archive status=failed date=%s error=%s http_status=%s',filing,diagnostic['error'],diagnostic['http_status'])
        return {'status':'failed',**diagnostic}
    finally:
        if client:client.close()

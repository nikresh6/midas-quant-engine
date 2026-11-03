"""Point-in-time macro/proxy catalog. Observation dates are NOT release dates."""
from datetime import datetime, timezone, timedelta
import hashlib
import json
import math
import requests

CATALOG = {
    'GS10':('Treasury 10-year yield','rates'),
    'TB3MS':('Treasury 3-month yield','rates'),
    'T10Y3M':('10-year less 3-month yield','yield_curve'),
    'CPIAUCSL':('Consumer prices','inflation'),
    'USREC':('Recession indicator (retrospective dating)','cycle'),
    'VIXCLS':('CBOE VIX','volatility'),
    'BAA10Y':('Baa corporate yield spread','credit'),
    'DTWEXBGS':('Broad trade-weighted dollar','dollar'),
    'M2SL':('M2 money stock','liquidity'),
    'SP500':('S&P 500 index; licensed coverage may be limited','equity_proxy'),
}
RESTRICTED_SERIES = {'BAA10Y','SP500'}  # Rights verification required before ingestion/redistribution.
INCEPTION = {'SPY':'1993-01-22','QQQ':'1999-03-10','IWM':'2000-05-22','TLT':'2002-07-22','GLD':'2004-11-18'}


def validate_observations(rows):
    dates=[r['date'] for r in rows]
    if dates!=sorted(set(dates)):
        raise ValueError('Unique ordered observations required')
    for r in rows:
        datetime.fromisoformat(r['date'])
        if not math.isfinite(float(r['value'])):
            raise ValueError('Finite observation required')
        if r.get('available_at'):
            stamp=datetime.fromisoformat(r['available_at'])
            if stamp.tzinfo is None or stamp.date().isoformat()<r['date']:
                raise ValueError('Publication timestamp precedes observation or lacks timezone')


def point_in_time(rows, at):
    """Fail closed for revised/current-vintage or unknown publication timing."""
    if at.tzinfo is None:
        raise ValueError('Aware decision time required')
    eligible=[r for r in rows if r.get('vintage_verified') is True and r.get('available_at')
              and datetime.fromisoformat(r['available_at'])<=at and r['date']<=at.date().isoformat()]
    return max(eligible,key=lambda r:(r['date'],r['available_at'])) if eligible else None


def fred_series(series, start='1776-01-01', session=None):
    """Public graph CSV for descriptive regime context, never causal labels."""
    import csv, io
    if series not in CATALOG:
        raise ValueError('Unreviewed series')
    response=(session or requests).get('https://fred.stlouisfed.org/graph/fredgraph.csv',
                                     params={'id':series,'cosd':start},timeout=25)
    response.raise_for_status()
    rows=[]
    for row in csv.DictReader(io.StringIO(response.text)):
        value=row.get(series)
        if value in (None,'','.'):
            continue
        rows.append({'date':row.get('observation_date') or row.get('DATE'), 'value':float(value),
                     'available_at':None,'vintage_verified':False})
    validate_observations(rows)
    return {'id':series,'title':CATALOG[series][0],'category':CATALOG[series][1],
            'rows':rows,'provider':'FRED','source_url':'https://fred.stlouisfed.org/series/'+series,
            'downloaded_at':datetime.now(timezone.utc).isoformat(),
            'causal_eligible':False,'kind':'macroeconomic or index proxy; not ETF returns',
            'limitation':'Latest revised vintage; exact historical publication timestamps unavailable'}


def refresh_macro(store, now=None, fetcher=fred_series, full=False, max_fetch=1):
    now=now or datetime.now(timezone.utc)
    result=[]
    fetches=0
    for series in CATALOG:
        if series in RESTRICTED_SERIES:
            result.append({'id':series,'status':'blocked_rights_review','rows':[]})
            continue
        key='macro:v3:'+series
        retry_key='macro-retry:v3:'+series
        old=store.get_state(key)
        retry=store.get_state(retry_key) or {}
        if not full and retry.get('not_before') and datetime.fromisoformat(retry['not_before'])>now:
            result.append(old if old else {'id':series,'status':'retry_deferred','rows':[]})
            continue
        if not full and old and (now-datetime.fromisoformat(old['downloaded_at'])).total_seconds()<86400:
            result.append(old)
            continue
        if fetches >= max_fetch:
            result.append(old if old else {'id':series,'status':'pending_refresh','rows':[]})
            continue
        fetches += 1
        # Overlap recent observations, preserve full historical descriptive values.
        start=(datetime.fromisoformat(old['rows'][-1]['date'])-timedelta(days=400)).date().isoformat() if not full and old and old.get('rows') else '1776-01-01'
        try:
            new=fetcher(series,start=start)
            merged={x['date']:x for x in (old or {}).get('rows',[])}
            merged.update({x['date']:x for x in new['rows']})
            new['rows']=sorted(merged.values(),key=lambda x:x['date'])
            new['fingerprint']=hashlib.sha256(json.dumps(new['rows'],sort_keys=True).encode()).hexdigest()
            store.set_state(key,new)
            # Cache lightweight metadata so dashboard polling never reads the
            # entire long-form 50+ year observation array for basic coverage.
            store.set_state('macro-summary:v3:'+series,{
                'id':series,'title':CATALOG[series][0],
                'category':CATALOG[series][1],
                'status':'available_descriptive_only',
                'first':new['rows'][0]['date'] if new['rows'] else None,
                'last':new['rows'][-1]['date'] if new['rows'] else None,
                'observations':len(new['rows']),
                'downloaded_at':new['downloaded_at'],
                'causal_eligible':False,
                'source_url':'https://fred.stlouisfed.org/series/'+series,
                'limitation':new.get('limitation','Latest revised observations, publication vintage not verified'),
            })
            store.set_state(retry_key,None)
            result.append(new)
        except (requests.RequestException, ValueError,KeyError) as exc:
            # One unavailable series must not starve the rest of the catalog.
            store.set_state(retry_key,{
                'attempted_at':now.isoformat(),
                'not_before':(now+timedelta(days=5)).isoformat(),
                'error_type':type(exc).__name__,
            })
            result.append({'id':series,'status':'unavailable','error_type':type(exc).__name__})
    return result


def catalog_summary(store):
    output=[]
    for series,(title,category) in CATALOG.items():
        summary=store.get_state('macro-summary:v3:'+series) if series not in RESTRICTED_SERIES else None
        if summary:
            output.append(summary)
            continue
        item={} if series in RESTRICTED_SERIES else store.get_state('macro:v3:'+series) or {}
        rows=item.get('rows') or []
        output.append({'id':series,'title':title,'category':category,
                       'status':'blocked_rights_review' if series in RESTRICTED_SERIES else 'available_descriptive_only' if rows else 'unavailable',
                       'first':rows[0]['date'] if rows else None,'last':rows[-1]['date'] if rows else None,
                       'observations':len(rows),'downloaded_at':item.get('downloaded_at'),
                       'causal_eligible':False,'source_url':'https://fred.stlouisfed.org/series/'+series,
                       'limitation':item.get('limitation','Publication vintage not verified')})
    return output


def yahoo_history(symbol, old=None, now=None):
    """Optional personal-research adapter; independently verify adjustments.

    Overlap updates compare adjusted closes. A changed vintage triggers a full
    refresh so differently adjusted snapshots are never silently spliced.
    """
    if symbol not in INCEPTION:
        raise ValueError('Fixed ETF universe only')
    import yfinance as yf
    now=now or datetime.now(timezone.utc)
    start=(datetime.fromisoformat(old['bars'][-1]['t'])-timedelta(days=21)).date().isoformat() if old and old.get('bars') else INCEPTION[symbol]
    def fetch(start_date):
        frame=yf.Ticker(symbol).history(start=start_date,end=now.date().isoformat(),auto_adjust=True,actions=True,raise_errors=True)
        bars=[{'t':t.to_pydatetime().isoformat(),'c':float(row['Close']), 'v':float(row['Volume'])}
              for t,row in frame.iterrows()]
        if not bars or any(b['t'][:10]<INCEPTION[symbol] or not math.isfinite(b['c']) or b['c']<=0 for b in bars):
            raise ValueError('Invalid ETF history')
        return bars
    bars=fetch(start)
    revised=False
    if old:
        lookup={b['t'][:10]:b for b in old['bars']}
        revised=any(d in lookup and abs(b['c']/lookup[d]['c']-1)>1e-7 for b in bars for d in [b['t'][:10]])
        if revised:
            bars=fetch(INCEPTION[symbol])
        else:
            lookup.update({b['t'][:10]:b for b in bars})
            bars=sorted(lookup.values(),key=lambda b:b['t'])
    return {'symbol':symbol,'kind':'actual_etf_trading_history','provider':'Yahoo Finance via yfinance',
            'source_url':f'https://finance.yahoo.com/quote/{symbol}/history/',
            'adjustment':'auto_adjust OHLC, vendor total-return adjustment unverified',
            'independently_verified':False,'bars':bars,'downloaded_at':now.isoformat(),
            'full_refresh_due_to_revision':revised,'fingerprint':hashlib.sha256(json.dumps(bars,sort_keys=True).encode()).hexdigest()}



def refresh_long_history(store, now=None, fetcher=yahoo_history, max_fetch=1):
    """Stage one real, independently unverified ETF history per daily cycle.

    This research-only cache is never treated as point-in-time broker evidence.
    Switching the active price cohort requires a separately reviewed decision.
    No price series is patched onto an existing Alpaca-adjusted history.
    """
    from .history import completed_cutoff
    now = now or datetime.now(timezone.utc)
    if not 0 <= max_fetch <= len(INCEPTION):
        raise ValueError('Invalid bounded refresh count')
    cutoff = completed_cutoff(now)
    results = []
    fetched = 0
    for symbol in INCEPTION:
        key = 'long-history:v3:' + symbol
        summary_key = 'long-history-summary:v3:' + symbol
        old_summary = store.get_state(summary_key) or {}
        retry_key = 'long-history-retry:v3:' + symbol
        retry = store.get_state(retry_key) or {}
        deferred = retry.get('not_before') and datetime.fromisoformat(retry['not_before']) > now
        stamp = old_summary.get('downloaded_at')
        fresh = False
        if stamp:
            fresh = 0 <= (now - datetime.fromisoformat(stamp)).total_seconds() < 4 * 86400
        if fresh or deferred or fetched >= max_fetch:
            results.append({'symbol':symbol,'status':'cached' if fresh else 'retry_deferred' if deferred else 'pending'})
            continue
        fetched += 1
        try:
            old = store.get_state(key)
            candidate = fetcher(symbol, old=old, now=now)
            if candidate.get('symbol') != symbol or candidate.get('kind') != 'actual_etf_trading_history':
                raise ValueError('Wrong or synthetic instrument history')
            validate_etf_history(symbol, candidate['bars'], cutoff)
            bars = candidate['bars']
            # Store a complete provider-consistent cohort; no mixing vendors.
            store.set_state(key, candidate)
            store.set_state(summary_key, {
                'symbol':symbol, 'status':'staged_unverified',
                'first':bars[0]['t'][:10], 'last':bars[-1]['t'][:10],
                'observations':len(bars),
                'provider':candidate['provider'],
                'source_url':candidate['source_url'],
                'fingerprint':candidate['fingerprint'],
                'downloaded_at':candidate['downloaded_at'],
                'causal_eligible':False,
                'limitation':'Vendor adjustments unverified; not used in execution or forward outcomes',
            })
            store.set_state(retry_key,None)
            results.append({'symbol':symbol,'status':'staged_unverified',
                            'observations':len(bars)})
        except Exception as exc:
            # A provider outage must not block other ETFs indefinitely.
            store.set_state(retry_key,{
                'attempted_at':now.isoformat(),
                'not_before':(now+timedelta(days=5)).isoformat(),
                'error_type':type(exc).__name__,
            })
            results.append({'symbol':symbol,'status':'unavailable',
                            'error_type':type(exc).__name__})
    return results


def long_history_summary(store):
    """Small metadata only. Never read the multi-megabyte price arrays for UI."""
    out = []
    for symbol, inception in INCEPTION.items():
        saved = store.get_state('long-history-summary:v3:' + symbol) or {}
        out.append({
            'symbol':symbol, 'inception':inception,
            'first':saved.get('first'), 'last':saved.get('last'),
            'observations':saved.get('observations',0),
            'source_url':saved.get('source_url'),
            'status':saved.get('status','not_loaded'),
            'causal_eligible':False, 'active_for_research':False,
            'limitation':'Actual ETF history only, no pre-inception returns. Staged prices are unverified.',
        })
    return out


def validate_etf_history(symbol,bars,cutoff):
    """Reject pre-inception, unordered, future, stale and invalid cached bars."""
    if symbol not in INCEPTION or len(bars)<400:
        raise ValueError('Insufficient reviewed ETF history')
    times=[datetime.fromisoformat(b['t'].replace('Z','+00:00')) for b in bars]
    dates=[t.date() for t in times]
    if any(t.tzinfo is None for t in times) or dates!=sorted(set(dates)):
        raise ValueError('Ordered unique aware ETF session timestamps required')
    earliest=datetime.fromisoformat(INCEPTION[symbol]).date()
    if (dates[0]-earliest).days>90:
        raise ValueError('History provider returned truncated preexisting ETF history')
    if dates[0].isoformat()<INCEPTION[symbol] or dates[-1]>cutoff or (cutoff-dates[-1]).days>7:
        raise ValueError('ETF history outside valid inception/freshness range')
    if any(not math.isfinite(float(b['c'])) or float(b['c'])<=0 for b in bars):
        raise ValueError('Invalid ETF close')
    if any((b-a).days>10 for a,b in zip(dates,dates[1:])):
        raise ValueError('ETF history has an unexplained session gap')

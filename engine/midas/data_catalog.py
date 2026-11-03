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
        old=store.get_state(key)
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
            result.append(new)
        except (requests.RequestException, ValueError,KeyError) as exc:
            result.append({'id':series,'status':'unavailable','error_type':type(exc).__name__})
    return result


def catalog_summary(store):
    output=[]
    for series,(title,category) in CATALOG.items():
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


def validate_etf_history(symbol,bars,cutoff):
    """Reject pre-inception, unordered, future, stale and invalid cached bars."""
    if symbol not in INCEPTION or len(bars)<400:
        raise ValueError('Insufficient reviewed ETF history')
    times=[datetime.fromisoformat(b['t'].replace('Z','+00:00')) for b in bars]
    dates=[t.date() for t in times]
    if any(t.tzinfo is None for t in times) or dates!=sorted(set(dates)):
        raise ValueError('Ordered unique aware ETF session timestamps required')
    if dates[0].isoformat()<INCEPTION[symbol] or dates[-1]>cutoff or (cutoff-dates[-1]).days>7:
        raise ValueError('ETF history outside valid inception/freshness range')
    if any(not math.isfinite(float(b['c'])) or float(b['c'])<=0 for b in bars):
        raise ValueError('Invalid ETF close')
    if any((b-a).days>10 for a,b in zip(dates,dates[1:])):
        raise ValueError('ETF history has an unexplained session gap')

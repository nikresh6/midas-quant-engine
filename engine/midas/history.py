"""Persistent, bounded daily history for the fixed five-ETF universe.

Refresh a complete adjusted snapshot once per completed-session cutoff. Do not
splice differently adjusted vintages across dividends, splits or corrections.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import math
from .alpaca import AlpacaError

HISTORY_START = '2016-01-01T00:00:00+00:00'
HISTORY_FEED = 'sip'
HISTORY_VERSION = 'daily-sip-all-2016-v1'
ET = ZoneInfo('America/New_York')


def completed_cutoff(now):
    local = now.astimezone(ET)
    return (local.date() if (local.hour, local.minute) >= (16, 30)
            else local.date() - timedelta(days=1))


def validate_history(bars, cutoff):
    if not bars:
        raise AlpacaError('Daily history is empty')
    dates = [datetime.fromisoformat(b['t'].replace('Z', '+00:00')).astimezone(ET).date() for b in bars]
    if dates != sorted(set(dates)):
        raise AlpacaError('Daily history contains duplicate or unordered sessions')
    if any(not math.isfinite(float(b['c'])) or float(b['c']) <= 0 for b in bars):
        raise AlpacaError('Daily history contains invalid closes')
    if dates[0].isoformat() > '2016-01-15':
        raise AlpacaError('Daily history did not reach January 2016')
    if dates[-1] > cutoff or (cutoff-dates[-1]).days > 7:
        raise AlpacaError('Daily history is incomplete or stale at the requested cutoff')
    if any((b-a).days > 10 for a,b in zip(dates, dates[1:])):
        raise AlpacaError('Daily history has a gap longer than ten calendar days')
    # Broad coverage floor, not a claim that every exchange session is present.
    if len(bars) < max(1, int((cutoff-dates[0]).days * .60)):
        raise AlpacaError('Daily history has insufficient session coverage')


def daily_history(broker, store, symbols, now=None, required_session=None):
    now = now or datetime.now(timezone.utc)
    cutoff = completed_cutoff(now)
    def require_latest(bars):
        if required_session and bars[-1]['t'][:10]!=required_session:
            raise AlpacaError('Completed exchange session unavailable: '+required_session)
    # A separately ingested, consistent-vintage long-history cache can replace
    # the 2016-limited provider cohort. Never splice Yahoo and Alpaca prices.
    provider=store.get_state('research-history-provider:v3') or 'alpaca_sip'
    if provider not in ('alpaca_sip', 'yahoo_cache'):
        raise AlpacaError('Unreviewed historical price provider')
    # Merely completing a research-only Yahoo cache must not silently replace
    # live Alpaca price histories or invalidate frozen training models.
    if provider=='yahoo_cache':
        long_cache={s:store.get_state('long-history:v3:'+s) for s in symbols}
        result={}
        for symbol,item in long_cache.items():
            if not item or item.get('kind')!='actual_etf_trading_history':
                raise AlpacaError('Long-history cohort unavailable; no provider substitution')
            bars=item['bars']
            from .data_catalog import validate_etf_history
            validate_etf_history(symbol,bars,cutoff)
            if (cutoff-datetime.fromisoformat(bars[-1]['t']).date()).days>7:
                raise AlpacaError('Long-history cache stale; refresh the same provider')
            require_latest(bars)
            result[symbol]=bars
        return result

    data, missing = {}, []
    for symbol in symbols:
        cached = store.get_state(f'history:{HISTORY_VERSION}:{symbol}')
        if cached and cached.get('cutoff') == cutoff.isoformat():
            try:
                validate_history(cached['bars'], cutoff)
                require_latest(cached['bars'])
                data[symbol] = cached['bars']
                continue
            except (AlpacaError, KeyError, ValueError, TypeError):
                pass  # Invalid cache must be refetched, never silently trusted.
        missing.append(symbol)
    if missing:
        pending={}
        for symbol in missing:
            cached=store.get_state(f'history:{HISTORY_VERSION}:{symbol}')
            start=HISTORY_START
            if cached and cached.get('bars'):
                # Only merge consistent adjusted vintages. Compare a 21-day
                # overlap; any correction/corporate-action revision refetches.
                last=datetime.fromisoformat(cached['bars'][-1]['t'].replace('Z','+00:00'))
                start=(last-timedelta(days=21)).isoformat()
            fetched=broker.daily_bars([symbol],start=start,now=now,feed=HISTORY_FEED)
            incoming=fetched.get(symbol,[])
            bars=incoming
            if cached and start!=HISTORY_START:
                old={b['t']:b for b in cached['bars']}
                overlap=[b for b in incoming if b['t'] in old]
                revised=not overlap or any(abs(float(b['c'])/float(old[b['t']]['c'])-1)>1e-8 for b in overlap)
                if revised:
                    bars=broker.daily_bars([symbol],start=HISTORY_START,now=now,feed=HISTORY_FEED).get(symbol,[])
                else:
                    old.update({b['t']:b for b in incoming})
                    bars=sorted(old.values(),key=lambda b:b['t'])
            validate_history(bars,cutoff)
            require_latest(bars)
            pending[symbol]=bars
        for symbol,bars in pending.items():
            data[symbol]=bars
            store.set_state(f'history:{HISTORY_VERSION}:{symbol}',{
                'cutoff':cutoff.isoformat(),'fetched_at':now.isoformat(),
                'requested_start':HISTORY_START,'feed':HISTORY_FEED,
                'adjustment':'all','bars':bars,'update_mode':'overlap_checked_incremental'})
    return data


def coverage(bars, training_count, timeframe):
    return {'first_bar':bars[0]['t'], 'last_bar':bars[-1]['t'],
            'bars':len(bars), 'training_start':bars[0]['t'],
            'training_end':bars[training_count-1]['t'],
            'training_bars':training_count, 'holdout_start':bars[training_count]['t'],
            'holdout_bars':len(bars)-training_count,
            'requested_start':HISTORY_START if timeframe != 'hourly' else None,
            'feed':HISTORY_FEED if timeframe != 'hourly' else 'iex',
            'adjustment':'all', 'timeframe':'1Hour' if timeframe == 'hourly' else '1Day'}

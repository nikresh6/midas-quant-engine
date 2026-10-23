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


def daily_history(broker, store, symbols, now=None):
    now = now or datetime.now(timezone.utc)
    cutoff = completed_cutoff(now)
    data, missing = {}, []
    for symbol in symbols:
        cached = store.get_state(f'history:{HISTORY_VERSION}:{symbol}')
        if cached and cached.get('cutoff') == cutoff.isoformat():
            try:
                validate_history(cached['bars'], cutoff)
                data[symbol] = cached['bars']
                continue
            except (AlpacaError, KeyError, ValueError, TypeError):
                pass  # Invalid cache must be refetched, never silently trusted.
        missing.append(symbol)
    if missing:
        fetched = broker.daily_bars(missing, start=HISTORY_START, now=now, feed=HISTORY_FEED)
        # Validate the entire batch before any successful cache write.
        for symbol in missing:
            validate_history(fetched.get(symbol, []), cutoff)
        for symbol in missing:
            data[symbol] = fetched[symbol]
            store.set_state(f'history:{HISTORY_VERSION}:{symbol}', {
                'cutoff':cutoff.isoformat(), 'fetched_at':now.isoformat(),
                'requested_start':HISTORY_START, 'feed':HISTORY_FEED,
                'adjustment':'all', 'bars':fetched[symbol]})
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

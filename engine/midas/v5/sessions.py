"""The exchange's own calendar for the days ahead.

The rest of the engine asks only about days that have happened. The page also needs to say which
open an order is waiting for, and that can be four days away or on a day that closes early.
Nothing here changes a decision, a fill or a price.
"""
from datetime import date, timedelta
from .etf_runtime import NY, lease

KEY = 'v5:sessions'
BACK, AHEAD, MOST = 10, 21, 40


def clean(rows):
    """Exchange dates with their opening and closing times. Anything malformed is refused, not guessed."""
    if not isinstance(rows, list) or not rows or len(rows) > MOST:
        raise ValueError('Invalid exchange calendar')
    out = []
    for r in rows:
        day, opens, closes = date.fromisoformat(r['date']).isoformat(), r['open'][:5], r['close'][:5]
        for clock in (opens, closes):
            hour, minute = clock.split(':')
            if len(clock) != 5 or not (0 <= int(hour) < 24 and 0 <= int(minute) < 60):
                raise ValueError('Invalid exchange hours')
        if opens >= closes:
            raise ValueError('Invalid exchange hours')
        out.append({'date': day, 'open': opens, 'close': closes})
    if len({r['date'] for r in out}) != len(out):
        raise ValueError('Repeated exchange date')
    return sorted(out, key=lambda r: r['date'])


def run_step(store, broker, calendar, now):
    """One request a day. A failure keeps the last calendar, which still covers the coming weeks."""
    today = now.astimezone(NY).date()
    if (store.get_state(KEY) or {}).get('checked') == today.isoformat():
        return {'status': 'already_saved'}
    key = lease('v5:sessions', now)
    if not store.claim_job(key):
        return {'status': 'already_running_or_complete'}
    try:
        rows = clean(broker.get('/v2/calendar', params={'start': (today-timedelta(days=BACK)).isoformat(), 'end': (today+timedelta(days=AHEAD)).isoformat()}))
        store.set_state(KEY, {'checked': today.isoformat(), 'saved_at': now.isoformat(), 'rows': rows})
        store.complete_job(key, 'completed', {'days': len(rows)})
        return {'status': 'completed', 'days': len(rows)}
    except Exception as exc:
        store.complete_job(key, 'failed', {'error_type': type(exc).__name__})
        raise


def view(store):
    return (store.get_state(KEY) or {}).get('rows', [])

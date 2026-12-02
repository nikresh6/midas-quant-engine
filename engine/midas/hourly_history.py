"""Accumulate fixed-start hourly history, archiving revised data vintages."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import math

from .alpaca import AlpacaError


def _index(bars):
    times = [b['t'] for b in bars]
    if times != sorted(set(times)):
        raise AlpacaError('Hourly history contains duplicate or unordered timestamps')
    if any(not math.isfinite(float(b['c'])) or float(b['c']) <= 0 for b in bars):
        raise AlpacaError('Hourly history contains invalid closes')
    return {b['t']: b for b in bars}


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             allow_nan=False).encode()).hexdigest()


def _changed(old, incoming):
    return any(abs(float(b['c']) / float(old[b['t']]['c']) - 1) > 1e-8
               for b in incoming if b['t'] in old)


def _refresh(broker, symbol, previous, incoming):
    # Re-download the same IEX/all-adjusted cohort from its original first bar.
    # A rolling 210-day replacement could erase previously inspected history.
    first = datetime.fromisoformat(previous[0]['t'].replace('Z', '+00:00'))
    days = max(3, (datetime.now(timezone.utc) - first).days + 2)
    full = broker.hourly_bars([symbol], days).get(symbol, [])
    full = [b for b in full if b['t'] >= previous[0]['t']]
    incoming = [b for b in incoming if b['t'] >= previous[0]['t']]
    old, new, recent = _index(previous), _index(full), _index(incoming)
    if not full or full[0]['t'] != previous[0]['t']:
        raise AlpacaError(f'Hourly {symbol} refresh missing original first bar')
    if set(old) != {t for t in new if t <= previous[-1]['t']}:
        raise AlpacaError(f'Hourly {symbol} refresh changed historical timestamp coverage; manual review required')
    if not incoming or not set(recent).issubset(new) or _changed(new, incoming):
        raise AlpacaError(f'Hourly {symbol} refresh disagrees with recent vendor observations')
    if full[-1]['t'] < max(previous[-1]['t'], incoming[-1]['t']):
        raise AlpacaError(f'Hourly {symbol} refresh is stale')
    return full


def hourly_history(broker, store, symbols, metadata=None):
    cached = {s: store.get_state('hourly-history:v3:' + s) for s in symbols}
    days = 3 if all(cached.values()) else 210
    fresh = broker.hourly_bars(symbols, days)
    output, pending, archives, details = {}, {}, {}, {}
    for symbol in symbols:
        incoming = fresh.get(symbol, [])
        if not incoming:
            output[symbol] = []
            continue
        prior = cached.get(symbol) or {}
        previous = prior.get('bars') or []
        old, new = _index(previous), _index(incoming)
        overlap = set(old) & set(new)
        revision = bool(previous and (not overlap or _changed(old, incoming)))
        vintage = prior.get('vintage', 'original-v3')
        if revision:
            bars = _refresh(broker, symbol, previous, incoming)
            boundary = store.get_state('research-boundary:v3:hourly:' + symbol)
            if boundary and (boundary['first_bar'] != bars[0]['t'] or
                             boundary['training_end'] not in {b['t'] for b in bars}):
                raise AlpacaError(f'Hourly {symbol} refresh violates frozen training boundary')
            archive_key = 'hourly-archive:v3:' + symbol + ':' + _digest(prior)
            archives[archive_key] = prior
            vintage = _digest(bars)
            details[symbol] = {'vintage': vintage, 'previous_vintage': prior.get('vintage', 'original-v3'),
                               'archive_key': archive_key, 'revision': True,
                               'scope': 'retrospective_revised_history_only'}
        else:
            # Ignore vendor bars before the fixed original start.
            old.update({t: b for t, b in new.items() if not previous or t >= previous[0]['t']})
            bars = sorted(old.values(), key=lambda b: b['t'])
            details[symbol] = {'vintage': vintage, 'revision': False,
                               'scope': 'historical_reporting_only'}
        if len(bars) > 25000:
            raise AlpacaError('Hourly cohort capacity reached; archive and reviewed new cohort required')
        output[symbol] = bars
        pending[symbol] = {**prior, 'bars': bars, 'vintage': vintage}
        if revision:
            pending[symbol]['last_revision'] = details[symbol]
        elif prior.get('last_revision'):
            details[symbol]['last_revision'] = prior['last_revision']
    # Validate the entire batch before writing. Archive every old revision
    # immutably and verify readback before changing any active dataset.
    # A quota/permission failure leaves the old active cohort intact.
    for key, prior in archives.items():
        store.state_once(key, prior)
        if store.get_state(key) != prior:
            raise AlpacaError('Hourly archive readback failed; active data unchanged')
    for symbol, value in pending.items():
        store.set_state('hourly-history:v3:' + symbol, value)
    if metadata is not None:
        metadata.update(details)
    return output

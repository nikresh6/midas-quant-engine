"""Total-return paper ledger shared by every v5 portfolio.

The v2 ledgers value raw prices, which silently drops dividends and mistakes
splits for losses. Here a holding is a dollar value that grows by ratios taken
inside ONE adjusted price vintage (open/previous close, close/open), so later
dividend or split revisions cannot distort it and history is never rewritten.

An intent written at close t is a commitment made before the next open. It
fills at that open even if the bookkeeping job runs late; it is never created
or changed retrospectively.
"""
from copy import deepcopy
from hashlib import sha256
from math import isclose, isfinite

VERSION = 'total-return-ledger-v1'
CAPITAL = 10_000.
COST = .0010
HISTORY = 1500
FILLS = 600


def positive(x):
    return type(x) in (int, float) and isfinite(x) and x > 0


def empty(strategy_id, capital=CAPITAL):
    return {'version': VERSION, 'strategy_id': strategy_id, 'capital': capital, 'cash': capital, 'equity': capital,
            'holdings': {}, 'pending': None, 'history': [], 'fills': [], 'realized': 0., 'costs': 0.,
            'peak': capital, 'last_session': None, 'unpriced': []}


def check(ledger):
    total = ledger['cash']+sum(h['value'] for h in ledger['holdings'].values())
    if not isfinite(total) or ledger['cash'] < -1e-6 or any(h['value'] < 0 for h in ledger['holdings'].values()):
        raise ValueError('invalid v5 ledger')
    if not isclose(total, ledger['equity'], rel_tol=1e-9, abs_tol=1e-6):
        raise ValueError('v5 ledger does not reconcile')


def _fill(ledger, session, prices, recorded_at):
    intent = ledger['pending']
    ledger['pending'] = None
    if not intent or not intent['targets']:
        return
    equity = ledger['cash']+sum(h['value'] for h in ledger['holdings'].values())
    orders = []
    for symbol, target in sorted(intent['targets'].items()):
        bar = prices.get(symbol)
        current = ledger['holdings'].get(symbol, {}).get('value', 0.)
        if not bar or not positive(bar.get('open')) or symbol in ledger['unpriced']:
            continue
        orders.append((symbol, target*equity-current, bar['open']))
    # Sales first, so their proceeds can fund purchases at the same open.
    for symbol, change, price in sorted(orders, key=lambda x: (x[1] > 0, x[0])):
        if change > 0:
            change = min(change, ledger['cash']/(1+COST))
        if abs(change) < 1.:
            continue
        fee = abs(change)*COST
        holding = ledger['holdings'].get(symbol)
        realized = None
        before = holding['value'] if holding else 0.
        if change < 0:
            share = min(1., -change/before)
            basis = holding['basis']*share
            realized = -change-fee-basis
            ledger['realized'] += realized
            holding['basis'] -= basis
            holding['value'] += change
            if holding['value'] < 1e-6:
                del ledger['holdings'][symbol]
        elif holding:
            holding['value'] += change
            holding['basis'] += change+fee
        else:
            ledger['holdings'][symbol] = {'value': change, 'basis': change+fee, 'opened': session,
                                          'entry_price': price, 'reason': (intent.get('reasons') or {}).get(symbol)}
        ledger['cash'] -= change+fee
        ledger['costs'] += fee
        identity = f"{ledger['strategy_id']}:{intent['session']}:{session}:{symbol}"
        ledger['fills'].append({'id': sha256(identity.encode()).hexdigest()[:24], 'symbol': symbol,
                                'side': 'buy' if change > 0 else 'sell', 'decided': intent['session'],
                                'decision_recorded_at': intent['recorded_at'], 'session': session, 'price': price,
                                'dollars': abs(change), 'cost': fee, 'realized': realized,
                                'weight_before': before/equity, 'weight_after': (before+change)/equity,
                                'reason': (intent.get('reasons') or {}).get(symbol), 'booked_at': recorded_at,
                                'execution': 'Simulated at the next session open, 10 bp adverse cost. Not a broker fill.'})


def advance(ledger, sessions, bars, recorded_at):
    """Apply every session after last_session, in order. `sessions` includes last_session.

    bars: {symbol: {session: {'open','close'}}} from one adjusted vintage.
    """
    out = deepcopy(ledger)
    check(out)
    last = out['last_session']
    if last is None:
        if not sessions:
            return out
        out['last_session'] = sessions[-1]
        out['history'].append({'session': sessions[-1], 'equity': out['equity'], 'invested': 0.})
        return out
    if last not in sessions:
        raise ValueError('price history no longer contains the last valued session')
    index = sessions.index(last)
    for previous, session in zip(sessions[index:], sessions[index+1:]):
        out['unpriced'] = []
        day = {}
        for symbol, holding in out['holdings'].items():
            rows = bars.get(symbol, {})
            old, new = rows.get(holding.get('priced', previous)), rows.get(session)
            if not old or not new or not all(positive(v) for v in (old.get('close'), new.get('open'), new.get('close'))):
                out['unpriced'].append(symbol)
                continue
            holding['value'] *= new['open']/old['close']
        for symbol in set(out['holdings']) | set((out['pending'] or {}).get('targets', {})):
            row = bars.get(symbol, {}).get(session)
            if row:
                day[symbol] = row
        _fill(out, session, day, recorded_at)
        for symbol, holding in out['holdings'].items():
            if symbol in out['unpriced']:
                # Keep the last honest value; the next good bar bridges the gap in one ratio.
                holding.setdefault('priced', previous)
                continue
            holding['value'] *= day[symbol]['close']/day[symbol]['open']
            holding['price'] = day[symbol]['close']
            holding.pop('priced', None)
        invested = sum(h['value'] for h in out['holdings'].values())
        out['equity'] = out['cash']+invested
        out['peak'] = max(out['peak'], out['equity'])
        out['deepest'] = min(out.get('deepest', 0.), out['equity']/out['peak']-1)
        out['last_session'] = session
        out['history'].append({'session': session, 'equity': out['equity'], 'invested': invested/out['equity'],
                               **({'incomplete': True} if out['unpriced'] else {})})
    out['history'] = out['history'][-HISTORY:]
    out['fills'] = out['fills'][-FILLS:]
    check(out)
    return out


def weights(ledger):
    return {s: h['value']/ledger['equity'] for s, h in ledger['holdings'].items()}


def plan(ledger, session, targets, recorded_at, reasons=None, band=.02):
    """Record next-open targets. Small drifts are ignored; exits never are."""
    if ledger['last_session'] != session:
        raise ValueError('plan must follow valuation of the same session')
    total = sum(targets.values())
    # Journalled weights are rounded to six decimals, so a fully invested book can
    # sum to 1.000003. Scale that rounding away; anything larger is real leverage.
    if any(not isfinite(w) or w < 0 for w in targets.values()) or total > 1+1e-4:
        raise ValueError('targets must be long-only and unlevered')
    if total > 1:
        targets = {s: w/total for s, w in targets.items()}
    current = weights(ledger)
    chosen = {}
    for symbol, target in targets.items():
        now = current.get(symbol, 0.)
        if (target <= 1e-9 and now > 0) or abs(target-now) >= band:
            chosen[symbol] = float(target)
    ledger['pending'] = {'session': session, 'recorded_at': recorded_at, 'targets': chosen,
                         'reasons': {s: (reasons or {}).get(s) for s in chosen}} if chosen else None
    return chosen


def summary(ledger, benchmark=None):
    """Presentation numbers derived only from recorded sessions."""
    rows = ledger['history']
    returns = [b['equity']/a['equity']-1 for a, b in zip(rows, rows[1:])]
    from .stats import performance
    peak, deepest = ledger['capital'], ledger.get('deepest', 0.)
    for r in rows:
        peak = max(peak, r['equity'])
        deepest = min(deepest, r['equity']/peak-1)
    out = {'strategy_id': ledger['strategy_id'], 'equity': ledger['equity'], 'cash': ledger['cash'],
           'capital': ledger['capital'], 'total_return': ledger['equity']/ledger['capital']-1,
           'drawdown': ledger['equity']/ledger['peak']-1, 'max_drawdown': deepest, 'realized': ledger['realized'], 'costs': ledger['costs'],
           'sessions': max(0, len(rows)-1), 'performance': performance(returns) if len(returns) >= 20 else None,
           'since': rows[0]['session'] if rows else None, 'last_session': ledger['last_session'], 'unpriced': ledger['unpriced']}
    if benchmark:
        theirs = {r['session']: r['equity'] for r in benchmark['history']}
        shared = [r for r in rows if r['session'] in theirs]
        if len(shared) >= 2:
            a, b = shared[0], shared[-1]
            mine, other = b['equity']/a['equity']-1, theirs[b['session']]/theirs[a['session']]-1
            out['comparison'] = {'start': a['session'], 'end': b['session'], 'sessions': len(shared)-1,
                                 'return': mine, 'benchmark_return': other, 'excess': mine-other}
    return out

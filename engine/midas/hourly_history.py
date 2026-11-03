"""Accumulate a fixed-start hourly research cohort; never slide OOS into train."""
from .alpaca import AlpacaError


def hourly_history(broker,store,symbols):
    cached={s:store.get_state('hourly-history:v3:'+s) for s in symbols}
    # Initial seed needs enough data for all strategies; overlap updates do not.
    days=3 if all(cached.values()) else 210
    fresh=broker.hourly_bars(symbols,days)
    output={}
    pending={}
    for symbol in symbols:
        incoming=fresh.get(symbol,[])
        if not incoming:
            output[symbol]=[]
            continue
        previous=(cached.get(symbol) or {}).get('bars') or []
        old={b['t']:b for b in previous}
        overlap=[b for b in incoming if b['t'] in old]
        if previous and not overlap:
            raise AlpacaError('Hourly overlap missing; review cohort recovery')
        if any(abs(float(b['c'])/float(old[b['t']]['c'])-1)>1e-8 for b in overlap):
            raise AlpacaError('Hourly adjusted vintage changed; reviewed cohort refresh required')
        old.update({b['t']:b for b in incoming})
        bars=sorted(old.values(),key=lambda b:b['t'])
        if len(bars)>25000:
            raise AlpacaError('Hourly cohort capacity reached; archive and reviewed new cohort required')
        output[symbol]=bars
        pending[symbol]={'bars':bars}
    for symbol,value in pending.items():
        store.set_state('hourly-history:v3:'+symbol,value)
    return output

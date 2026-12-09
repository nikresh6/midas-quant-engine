"""Point-in-time-aligned buy-and-hold comparisons for historical research.

These are reporting-only holdout diagnostics. No strategy may be selected on
these results, and historical returns never count as forward market evidence.
"""
import numpy as np
from .core import metrics

BENCHMARK_VERSION = 'benchmark-evidence-v1'
ENTRY_COST = .0008  # Same fixed 8-bp initial buy cost as existing comparisons.


def _comparison(strategy, reference):
    observed = metrics(strategy)
    baseline = metrics(reference)
    diff = np.asarray(strategy, dtype=float) - np.asarray(reference, dtype=float)
    spread = float(np.std(diff, ddof=1))
    information = float(np.mean(diff) / spread * np.sqrt(252)) if spread > 1e-12 else 0.
    return {
        'strategy_total_return':observed['total_return'],
        'benchmark_total_return':baseline['total_return'],
        'excess_total_return':observed['total_return']-baseline['total_return'],
        'strategy_cagr':observed['cagr'],
        'benchmark_cagr':baseline['cagr'],
        'annualized_excess_return':observed['cagr']-baseline['cagr'],
        'information_ratio':information,
        'strategy_sharpe':observed['sharpe'],
        'benchmark_sharpe':baseline['sharpe'],
        'sharpe_difference':observed['sharpe']-baseline['sharpe'],
        'strategy_max_drawdown':observed['max_drawdown'],
        'benchmark_max_drawdown':baseline['max_drawdown'],
        'outperformed':bool(observed['total_return']>baseline['total_return']),
        'sessions':len(strategy),
    }


def compare_holdout(net, etf_prices, spy_prices, lower):
    """Evaluate a fixed strategy on exactly the same dates as both benchmarks.

    net includes strategy position-change costs. Benchmarks pay one 8bp entry
    fee at the holdout start. SPY must cover the exact asset sessions.
    Unaligned or unverified SPY data must never produce a fabricated alpha.
    """
    net=np.asarray(net,dtype=float)
    p=np.asarray(etf_prices,dtype=float)
    if p.ndim!=1 or net.ndim!=1 or len(net)!=len(p)-1:
        raise ValueError('Price and return lengths differ')
    if type(lower) is not int or lower<0 or len(net)-lower<30:
        raise ValueError('Insufficient chronological holdout')
    if not np.isfinite(p).all() or (p<=0).any() or not np.isfinite(net).all():
        raise ValueError('Nonfinite inputs')
    strategy=net[lower:]
    etf=p[1:]/p[:-1]-1
    etf=etf[lower:].copy()
    etf[0]-=ENTRY_COST
    result={
        'version':BENCHMARK_VERSION,'scope':'reused_historical_holdout',
        'independent':False,'execution_authorization':False,
        'benchmark_cost':'8bps initial buy-and-hold entry, strategy costs in net returns',
        'etf':_comparison(strategy,etf),
        'spy':None,
        'spy_status':'unavailable_not_aligned',
    }
    if spy_prices is not None:
        spy=np.asarray(spy_prices,dtype=float)
        if spy.shape==p.shape and np.isfinite(spy).all() and (spy>0).all():
            baseline=spy[1:]/spy[:-1]-1
            baseline=baseline[lower:].copy()
            baseline[0]-=ENTRY_COST
            result['spy']=_comparison(strategy,baseline)
            result['spy_status']='aligned'
    return result


def align_spy_bars(bars, spy_bars):
    """Return same-session SPY closes, otherwise None, never gap-fill data."""
    if not bars or not spy_bars:
        return None
    ref={}
    for bar in spy_bars:
        stamp=bar.get('t','')[:10]
        if not stamp or stamp in ref:
            return None
        ref[stamp]=bar.get('c')
    dates=[b.get('t','')[:10] for b in bars]
    if len(set(dates))!=len(dates) or any(d not in ref for d in dates):
        return None
    try:
        values=np.asarray([float(ref[d]) for d in dates],dtype=float)
    except (ValueError,TypeError):
        return None
    return values if np.isfinite(values).all() and (values>0).all() else None

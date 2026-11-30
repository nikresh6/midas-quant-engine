"""Fixed prospective research control; never a broker portfolio or selection input."""
from math import isfinite, prod

COHORT_START = "2026-11-30"
COHORT_KEYS = tuple(f"{s}:trend:20:80" for s in ("SPY", "QQQ", "IWM", "TLT", "GLD"))
COHORT_ID = "equal-weight-trend-control-20261130-v1"


def summarize_cohort(rows):
    """Equal-weight daily sleeve returns on exact matching resolved decision dates.

    The rule and start are fixed before the first eligible decision. No holdout
    optimization, backfill, missing-return imputation or paper authorization.
    The underlying shadow sleeve costs are included; incremental portfolio
    rebalancing costs and actual fills are not represented.
    """
    groups = {key: {} for key in COHORT_KEYS}
    for key, stamp, earned, benchmark in rows:
        if key not in groups or str(stamp)[:10] < COHORT_START:
            continue
        if earned is None or benchmark is None:
            continue
        earned, benchmark = float(earned), float(benchmark)
        if not all(isfinite(x) and x > -1 for x in (earned, benchmark)):
            raise ValueError("Invalid cohort return")
        if stamp in groups[key]:
            raise ValueError("Duplicate cohort decision date")
        groups[key][stamp] = (earned, benchmark)
    union = set().union(*(set(g) for g in groups.values()))
    dates = sorted(set.intersection(*(set(g) for g in groups.values())))
    returns = [sum(groups[k][d][0] for k in COHORT_KEYS)/len(COHORT_KEYS) for d in dates]
    benchmarks = [sum(groups[k][d][1] for k in COHORT_KEYS)/len(COHORT_KEYS) for d in dates]
    net = prod(1+r for r in returns)-1 if dates else None
    baseline = prod(1+r for r in benchmarks)-1 if dates else None
    wealth = peak = 1.
    drawdown = 0.
    for ret in returns:
        wealth *= 1+ret
        peak = max(peak, wealth)
        drawdown = min(drawdown, wealth/peak-1)
    return {
        "cohort_id": COHORT_ID, "start": COHORT_START, "keys": list(COHORT_KEYS),
        "sessions": len(dates), "unmatched_decision_dates": len(union)-len(dates),
        "first_decision": str(dates[0]) if dates else None,
        "latest_decision": str(dates[-1]) if dates else None,
        "return": net, "benchmark_return": baseline,
        "excess_return": net-baseline if dates else None,
        "drawdown": drawdown if dates else None,
        "paper_qualified": False, "research_only": True,
        "method": "Equal-weight daily hypothetical sleeves; shadow costs included; incremental portfolio rebalancing costs not modeled."
    }


def portfolio_control(store):
    mark = "%s" if store.host else "?"
    params = (*COHORT_KEYS, COHORT_START)
    with store.connect() as db:
        cur = db.cursor()
        cur.execute("SELECT strategy_key,bar_time,realized_return,benchmark_return "
                    "FROM strategy_shadows WHERE strategy_key IN ("+
                    ",".join([mark]*len(COHORT_KEYS))+") AND bar_time >= "+mark+
                    " AND evidence_policy='delayed-v3' AND realized_return IS NOT NULL "
                    "ORDER BY bar_time ASC LIMIT 5001", params)
        rows = cur.fetchall()
    if len(rows) > 5000:
        raise ValueError("Portfolio control exceeds bounded research query")
    return summarize_cohort(rows)

"""Cron-triggered, authenticated research on real completed Alpaca data."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import numpy as np
from .alpaca import Alpaca
from .core import TRAIN_SHARE, backtest, metrics, training_result, bootstrap_stress, signal
from .research import daily_idea, latest_dated_idea, all_candidates
from .learning import walk_forward_optimize
from .storage import Storage
from .paper import paper_cycle

SYMBOLS = ("SPY", "QQQ", "IWM", "TLT", "GLD")
ET = ZoneInfo("America/New_York")
CT = ZoneInfo("America/Chicago")

def evaluate(symbol, bars, idea, timeframe, simulations):
    bars = sorted((b for b in bars if b.get("t") and b.get("c")), key=lambda b: b["t"])
    prices = np.asarray([float(b["c"]) for b in bars])
    if len(prices) < 400 or not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError(symbol + ": insufficient valid completed bars")
    optimization = walk_forward_optimize(idea["candidates"], prices)
    chosen, score, train = optimization["selected"], optimization["score"], optimization["train"]
    returns = backtest(chosen, prices)
    lower = int(len(prices) * TRAIN_SHARE) - 1
    folds = [metrics(x) for x in np.array_split(returns[lower:], 3)]
    oos = metrics(returns[lower:])
    stress = bootstrap_stress(returns[lower:], n=simulations)
    held = signal(chosen, prices)[:-1]
    holdout_active_bars = int(np.count_nonzero(held[lower:]))
    baseline = metrics(prices[1:][lower:] / prices[:-1][lower:] - 1 - .0008 / len(returns[lower:]))
    gates = {"positive_oos": oos["total_return"] > 0,
             "stress_positive": stress["sharpe_p05"] > 0,
             "two_folds_positive": sum(x["total_return"] > 0 for x in folds) >= 2,
             "drawdown_limit": oos["max_drawdown"] > -.15,
             "beats_baseline_sharpe": oos["sharpe"] > baseline["sharpe"],
             "active_validation": optimization["selection_informative"] and holdout_active_bars > 0}
    return {"name": chosen.name, "date": bars[-1]["t"][:10], "asof": bars[-1]["t"],
            "strategy_key": f"{symbol}:{chosen.family}:{chosen.fast}:{chosen.slow}",
            "symbol": symbol, "family": chosen.family, "fast": chosen.fast,
            "slow": chosen.slow, "period": timeframe, "bars": len(prices),
            "source": "Alpaca IEX completed bars", "origin": "code strategy registry",
            "status": "RESEARCH_ONLY", "selection_score_train": score,
            "selection_informative": optimization["selection_informative"],
            "selection_status": optimization["selection_status"],
            "holdout_active_bars": holdout_active_bars,
            "activity_status": ("NO_TRADE" if holdout_active_bars == 0 else "ACTIVE"),
            "optimization": {key: value for key, value in optimization.items() if key != "selected"},
            "train": train, "out_of_sample": oos, "folds": folds,
            "baseline_oos": baseline, "robustness": stress, "gates": gates,
            "passed_research_gates": all(gates.values()),
            "signal": float(signal(chosen, prices)[-1]),
            "notes": "Selection on training data only. 3 chronological holdout folds. Bootstrap samples are not independent backtests."}

def run_research(period, now=None):
    now = now or datetime.now(timezone.utc)
    broker, store = Alpaca(), Storage()
    if period not in ("hourly", "midday", "daily"):
        raise ValueError("Invalid research period")
    research_date = now.astimezone(CT).date()
    idea = latest_dated_idea(research_date) if period == "midday" else daily_idea(research_date)
    data = broker.hourly_bars(SYMBOLS, 210) if period == "hourly" else broker.daily_bars(SYMBOLS, 900)
    valid, errors = [], []
    shadow_activity = []
    # A missing/stale feed is not a valid zero-return strategy. Record a
    # visible error instead of publishing a stale series as current research.
    data_health = {}
    for symbol in SYMBOLS:
        bars = data.get(symbol, [])
        data_health[symbol] = {"count":len(bars),
                               "latest":max((b.get("t","") for b in bars), default=None)}
    if period == "daily":
        for symbol in SYMBOLS:
            try:
                shadow_activity.append({"symbol": symbol, **store.observe_shadow(symbol, data.get(symbol, []), all_candidates())})
            except (ValueError, TypeError, KeyError, IndexError) as exc:
                errors.append(f"Shadow {symbol}: {exc}")
    for symbol in SYMBOLS:
        try:
            valid.append(evaluate(symbol, data.get(symbol, []), idea, period,
                                  200))
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            errors.append(str(exc)[:150])
    if not valid:
        raise RuntimeError("No assets scored; " + "; ".join(errors))
    valid.sort(key=lambda r: (r["passed_research_gates"], r["robustness"]["sharpe_p05"]), reverse=True)
    if period == "daily":
        symbol = valid[0]["symbol"]
        valid[0] = evaluate(symbol, data[symbol], idea, period, 10_000)
    for i, result in enumerate(valid, 1):
        result["rank"] = i
        store.add_research(result)
        store.add_experiment(period, result)
    if period == "daily":
        store.set_state("shadow_leaders", store.shadow_leaders(min_observations=60, limit=30))
    store.event("research_cycle", {"period": period, "idea": idea["title"],
                                  "scored": len(valid), "errors": errors,
                                  "data_health": data_health})
    return {"period": period, "idea": idea["title"], "scored": len(valid),
            "forward_observations": shadow_activity, "data_health": data_health,
            "leader": valid[0]["strategy_key"], "errors": errors}

def schedule(now):
    """After-close daily scoring uses completed IEX bars with a delay buffer."""
    et, ct = now.astimezone(ET), now.astimezone(CT)
    trading_day = et.weekday() < 5
    return {"hourly": trading_day and (9, 35) <= (et.hour, et.minute) <= (16, 35),
            "midday": trading_day and (12, 0) <= (ct.hour, ct.minute) <= (15, 55),
            "daily": trading_day and (et.hour, et.minute) >= (16, 45),
            "paper": trading_day and (12, 0) <= (et.hour, et.minute) <= (15, 30)}

def tick(now=None):
    now = now or datetime.now(timezone.utc)
    plan, store = schedule(now), Storage()
    jobs = []
    if plan["hourly"]:
        jobs.append(("hourly", now.strftime("%Y%m%d%H")))
    if plan["midday"]:
        jobs.append(("midday", now.astimezone(CT).strftime("%Y%m%d")))
    if plan["daily"]:
        jobs.append(("daily", now.astimezone(CT).strftime("%Y%m%d")))
    outcomes = []
    for period, slot in jobs:
        key = f"research:{period}:{slot}"
        if not store.claim_job(key):
            outcomes.append({"job": key, "status": "already_running_or_complete"})
            continue
        try:
            result = run_research(period, now)
            store.complete_job(key, "completed", result)
            outcomes.append({"job": key, "status": "completed", "result": result})
        except Exception as exc:
            store.complete_job(key, "failed", {"error": str(exc)[:200]})
            outcomes.append({"job": key, "status": "failed", "error": str(exc)[:200]})
    # Zero broker orders unless BOTH explicit environment flags are enabled.
    # Once enabled, broker-idempotent intent keys prevent duplicate daily orders.
    if plan["paper"]:
        try:
            outcome = paper_cycle(now)
            if outcome["status"] != "disabled":
                outcomes.append({"job":"paper", **outcome})
        except Exception as exc:
            outcomes.append({"job":"paper", "status":"failed", "error":str(exc)[:200]})
    return {"timestamp": now.isoformat(), "jobs": outcomes, "schedule": plan}

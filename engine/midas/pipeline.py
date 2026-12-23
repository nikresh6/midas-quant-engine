"""Cron-triggered, authenticated research on real completed Alpaca data."""
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import numpy as np
import logging
from .alpaca import Alpaca
from .core import TRAIN_SHARE, backtest, metrics, training_result, bootstrap_stress, signal
from .research import daily_idea, latest_dated_idea, diversified_idea, all_candidates
from .adaptive import registered_candidates, improve_daily
from .learning import (walk_forward_optimize, entry_indices, MIN_HOLDOUT_ENTRIES,
                       MIN_HOLDOUT_ACTIVE_BARS)
from .storage import Storage
from .history import daily_history, coverage
from .periods import period_diagnostics
from .paper import paper_cycle
from .evidence import comparisons, data_fingerprint, EVIDENCE_VERSION

logger = logging.getLogger(__name__)
SYMBOLS = ("SPY", "QQQ", "IWM", "TLT", "GLD")
ET = ZoneInfo("America/New_York")
CT = ZoneInfo("America/Chicago")

def daily_job_key(slot, phase='close'):
    # A completed pre-v3 job did not create v3 evidence, stress coverage or twins.
    # Preserve that history while admitting one real v3 computation per session.
    return f'research:daily:{slot}:{phase}:v3'

def evaluate(symbol, bars, idea, timeframe, simulations):
    bars = sorted((b for b in bars if b.get("t") and b.get("c")), key=lambda b: b["t"])
    prices = np.asarray([float(b["c"]) for b in bars])
    if len(prices) < 400 or not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError(symbol + ": insufficient valid completed bars")
    optimization = walk_forward_optimize(idea["candidates"], prices, idea.get("training_count"), idea.get("retired", ()))
    chosen, score, train = optimization["selected"], optimization["score"], optimization["train"]
    returns = backtest(chosen, prices)
    lower = optimization["training_prices"] - 1
    folds = [metrics(x) for x in np.array_split(returns[lower:], 3)]
    oos = metrics(returns[lower:])
    # All variants receive their OWN holdout diagnostics only AFTER the
    # training winner is locked. These fields never enter optimization.
    for candidate, trial in zip(idea["candidates"], optimization["trials"]):
        diagnostic_returns = backtest(candidate, prices)
        diagnostic_held = signal(candidate, prices)[:-1]
        trial["out_of_sample"] = metrics(diagnostic_returns[lower:])
        trial["holdout_entries"] = int(np.count_nonzero(entry_indices(diagnostic_held) >= lower))
        trial["holdout_active_bars"] = int(np.count_nonzero(diagnostic_held[lower:]))
        trial["holdout_reporting_only"] = True
        trial["diagnostics"] = comparisons(prices, diagnostic_held, lower)
        if timeframe != "hourly":
            trial["period_diagnostics"] = period_diagnostics(bars, diagnostic_returns, lower)
    held = signal(chosen, prices)[:-1]
    holdout_active_bars = int(np.count_nonzero(held[lower:]))
    holdout_entries = int(np.count_nonzero(entry_indices(held) >= lower))
    sufficient_oos = (holdout_entries >= MIN_HOLDOUT_ENTRIES and
                      holdout_active_bars >= MIN_HOLDOUT_ACTIVE_BARS)
    # Sparse activity makes resampled Sharpe quantiles unstable. Mark as
    # untestable instead of reporting e.g. a meaningless -24 Sharpe.
    stress = (bootstrap_stress(returns[lower:], n=simulations) if sufficient_oos else
              {"simulations":0, "status":"INSUFFICIENT_HOLDOUT_TRADES",
               "sharpe_p05":None, "cagr_p05":None, "drawdown_p05":None})
    baseline = metrics(prices[1:][lower:] / prices[:-1][lower:] - 1 - .0008 / len(returns[lower:]))
    gates = {"positive_oos": oos["total_return"] > 0,
             "stress_positive": stress["sharpe_p05"] is not None and stress["sharpe_p05"] > 0,
             "two_folds_positive": sum(x["total_return"] > 0 for x in folds) >= 2,
             "drawdown_limit": oos["max_drawdown"] > -.15,
             "beats_baseline_sharpe": oos["sharpe"] > baseline["sharpe"],
             "active_validation": optimization["selection_informative"],
             "robust_training": optimization["selection_robust"],
             "min_holdout_trades": sufficient_oos}
    chosen_trial = next(t for t in optimization["trials"]
                        if (t["family"], t["fast"], t["slow"]) ==
                        (chosen.family, chosen.fast, chosen.slow))
    return {"name": chosen.name, "date": bars[-1]["t"][:10], "asof": bars[-1]["t"],
            "evaluation_version": EVIDENCE_VERSION,
            "data_coverage": coverage(bars, optimization["training_prices"], timeframe),
            "period_diagnostics": chosen_trial.get("period_diagnostics"),
            "data_fingerprint": data_fingerprint(bars),
            "holdout_start": bars[lower + 1]["t"],
            "validation_provenance": {
                "parameter_selection": "first_55_percent_training_only",
                "holdout": "chronological_45_percent_reused_across_research_ideas",
                "independent_program_level_holdout": False,
                "price_adjustment_requested": "all",
                "price_adjustment_independently_verified": False,
                "independent_forward_sessions_required": 60,
            },
            "diagnostics": chosen_trial["diagnostics"],
            "strategy_key": f"{symbol}:{chosen.family}:{chosen.fast}:{chosen.slow}",
            "symbol": symbol, "family": chosen.family, "fast": chosen.fast,
            "slow": chosen.slow, "period": timeframe, "bars": len(prices),
            "source": "Alpaca IEX completed bars" if timeframe == "hourly" else "Alpaca SIP adjusted completed daily bars", "origin": "code strategy registry",
            "status": "RESEARCH_ONLY", "selection_score_train": score,
            "selection_informative": optimization["selection_informative"],
            "selection_status": optimization["selection_status"],
            "training_robustness": chosen_trial["training_robustness"],
            "holdout_active_bars": holdout_active_bars,
            "holdout_entries": holdout_entries,
            "min_holdout_entries": MIN_HOLDOUT_ENTRIES,
            "activity_status": ("NO_TRADE" if holdout_active_bars == 0 else
                                "TOO_FEW_TRADES" if not sufficient_oos else "ACTIVE"),
            "optimization": {key: value for key, value in optimization.items() if key != "selected"},
            "train": train, "out_of_sample": oos, "folds": folds,
            "baseline_oos": baseline, "robustness": stress, "gates": gates,
            "passed_research_gates": all(gates.values()),
            "signal": float(signal(chosen, prices)[-1]),
            "notes": "Selection on training data only. Three chronological holdout folds. Sparse-trade tests skip bootstrap and cannot qualify. Simulations are not independent backtests."}

def run_research(period, now=None, record_forward=True):
    now = now or datetime.now(timezone.utc)
    broker, store = Alpaca(), Storage()
    if period not in ("hourly", "midday", "daily"):
        raise ValueError("Invalid research period")
    research_date = now.astimezone(CT).date()
    if period == "midday":
        # A separate new-hypothesis experiment, not the main all-strategy audit.
        idea = latest_dated_idea(research_date)
    else:
        # Fair hourly and after-close comparisons: every registered strategy
        # variant receives the same train/OOS evaluation opportunity on each
        # of the five ETFs. Do not sample or rotate only a small subset.
        idea = {
            "title": "Complete registered strategy library",
            "family": "full_registry",
            "candidates": registered_candidates(store),
        }
    from .hourly_history import hourly_history
    hourly_metadata = {}
    data = hourly_history(broker,store,SYMBOLS,metadata=hourly_metadata) if period == 'hourly' else daily_history(broker,store,SYMBOLS,now)
    valid, errors = [], []
    matching_results = []
    ensemble_results = []
    shadow_activity = []
    learning_report = None
    market_state_recovery = None
    # A missing/stale feed is not a valid zero-return strategy. Record a
    # visible error instead of publishing a stale series as current research.
    data_health = {}
    for symbol in SYMBOLS:
        bars = data.get(symbol, [])
        data_health[symbol] = {"count":len(bars),
                               "first":min((b.get("t","") for b in bars), default=None),
                               "feed":"iex" if period == "hourly" else "sip",
                               "latest":max((b.get("t","") for b in bars), default=None)}
        if symbol in hourly_metadata:
            data_health[symbol]['history_vintage'] = hourly_metadata[symbol]
    if period == "daily":
        # FRED latest-vintage data are descriptive historical context only.
        # They must never enter point-in-time trading features without
        # independently verified publication vintages.
        try:
            from .data_catalog import refresh_macro
            macro_rows = refresh_macro(store, now=now)
            macro_summary = {
                "available_descriptive": sum(bool(x.get("rows")) for x in macro_rows),
                "blocked_rights": sum(x.get("status") == "blocked_rights_review" for x in macro_rows),
                "unavailable": sum(x.get("status") == "unavailable" for x in macro_rows),
                "causal_eligible": 0,
            }
        except Exception as exc:
            macro_summary = {"status": "unavailable", "error_type": type(exc).__name__}
            errors.append("Macro refresh: " + type(exc).__name__)
    if period == "daily":
        try:
            from .macro_regimes import historical_macro_analogues
            store.set_state('macro-analogue:latest:v3',historical_macro_analogues(store))
        except (ValueError,TypeError,KeyError) as exc:
            errors.append('Macro analogues: ' + type(exc).__name__)
            store.set_state('macro-analogue:latest:v3',{
                'status':'unavailable','causal_eligible':False,'paper_selection_enabled':False,
                'warning':'Historical macro analysis failed validation; no trading use permitted',
            })
    if period == "daily":
        # Load only one stale ETF history per cycle, then expose coverage,
        # without changing the currently frozen broker price cohort.
        try:
            from .data_catalog import refresh_long_history
            staged = refresh_long_history(store, now=now, max_fetch=1)
            etf_history_refresh = {
                "staged":sum(x.get("status") == "staged_unverified" for x in staged),
                "unavailable":[x["symbol"] for x in staged if x.get("status") == "unavailable"],
                "active_provider":store.get_state("research-history-provider:v3") or "alpaca_sip",
                "selection_eligible":False,
            }
        except Exception as exc:
            etf_history_refresh = {"status":"unavailable","error_type":type(exc).__name__}
            errors.append("ETF history refresh: " + type(exc).__name__)
    if period == "daily":
        from .ledger import monitor
        monitor(broker, store, now)
        from .matching_runtime import run_matching
        from .vintage_recovery import Recovery
        vintage_recovery = Recovery(store, broker, now)
        for symbol in SYMBOLS:
            try:
                matched = run_matching(store, symbol, data.get(symbol, []), now, record_forward,
                                       recovery=vintage_recovery)
                matching_results.append({'symbol':symbol,'model_id':matched['model_id'],
                                         'forward_sessions':matched['forward']['sessions'],
                                         'vintage_recovery':matched.get('vintage_recovery')})
            except Exception as exc:
                # Preserve existing research but expose a failed matching run.
                errors.append(f"Market matching {symbol}: {type(exc).__name__}: {str(exc)[:120]}")
    if period == "daily":
        # Existing shadow observations were made on IEX. Preserve that stream
        # instead of resolving an old IEX close against a new SIP close.
        shadow_data = broker.daily_bars(SYMBOLS, 320)
        for symbol in SYMBOLS:
            try:
                shadow_activity.append({"symbol": symbol, **store.observe_shadow(symbol, shadow_data.get(symbol, []), registered_candidates(store), record_signals=record_forward, observed_at=now)})
            except (ValueError, TypeError, KeyError, IndexError) as exc:
                errors.append(f"Shadow {symbol}: {exc}")
    from .research_runtime import frozen_count, audit_evaluation
    from .evaluation_cache import evaluate_cached
    training_counts={}
    for symbol in SYMBOLS:
        try:
            asset_idea=dict(idea)
            asset_bars=data.get(symbol,[])
            if len(asset_bars)>=400:
                training_counts[symbol]=frozen_count(store,symbol,period,asset_bars)
                asset_idea['training_count']=training_counts[symbol]
                asset_idea['retired']=[k.split(':',1)[1] for k in (store.get_state('retirement:keys:v3') or []) if k.startswith(symbol+':')]
            result=(evaluate_cached(store,evaluate,symbol,asset_bars,asset_idea,period,200)
                    if len(asset_bars)>=400 else evaluate(symbol,asset_bars,asset_idea,period,200))
            if period!='hourly' and store.get_state('research-history-provider:v3')=='yahoo_cache':
                result['source']='Yahoo Finance via yfinance; adjusted ETF history, independently unverified'
                if result.get('data_coverage'):
                    result['data_coverage'].update(feed='Yahoo actual ETF',requested_start=asset_bars[0]['t'])
            if symbol in hourly_metadata:
                result['history_vintage'] = hourly_metadata[symbol]
                if result.get('data_coverage'):
                    result['data_coverage']['history_vintage'] = hourly_metadata[symbol]
            valid.append(result)
            if result.get('optimization'):
                audit_evaluation(store,result,asset_bars,spy_bars=data.get('SPY'))
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            errors.append(str(exc)[:150])
    if not valid:
        raise RuntimeError("No assets scored; " + "; ".join(errors))
    # A null stress quantile means insufficient evidence, not a top-ranked
    # safe investment. A candidate with real trade evidence comes first.
    def rank_key(result):
        p05 = result["robustness"].get("sharpe_p05")
        return (bool(result["selection_informative"] and
                     result["gates"].get("min_holdout_trades")),
                bool(result["passed_research_gates"]),
                p05 if p05 is not None else float("-inf"))
    valid.sort(key=rank_key, reverse=True)
    if period == "daily" and valid[0]["gates"]["min_holdout_trades"]:
        symbol = valid[0]["symbol"]
        finalist_idea={**idea, 'training_count':training_counts.get(symbol),
                       'retired':[k.split(':',1)[1] for k in (store.get_state('retirement:keys:v3') or []) if k.startswith(symbol+':')]}
        previous=valid[0]
        valid[0] = evaluate_cached(store,evaluate,symbol,data[symbol],finalist_idea,period,10_000)
        valid[0]['source']=previous.get('source',valid[0].get('source'))
        if previous.get('data_coverage'):valid[0]['data_coverage']=previous['data_coverage']
    if period == "daily":
        # Freeze new research-only ensemble cohorts on real after-close observations.
        # No influence on legacy ranking, matching, paper approvals or optimization.
        from .etf_ensemble import run_symbol, latest_key
        cohort=store.get_state('research-history-provider:v3') or 'alpaca_sip'
        try:
            from .research_calendar import market_calendar
            ensemble_calendar=market_calendar(broker,datetime.now(timezone.utc))
        except Exception as exc:
            ensemble_calendar=[]
            errors.append('ETF ensemble outcome calendar: '+type(exc).__name__)
        for symbol in SYMBOLS:
            if symbol not in training_counts:continue
            try:
                observed_at=datetime.now(timezone.utc)
                same_day=observed_at.astimezone(ET).date()==now.astimezone(ET).date()
                asset_retired=[k.split(':',1)[1] for k in (store.get_state('retirement:keys:v3') or []) if k.startswith(symbol+':')]
                ensemble=run_symbol(store,symbol,data[symbol],training_counts[symbol],idea['candidates'],
                                    asset_retired,cohort,observed_at,record_forward and same_day,
                                    calendar=ensemble_calendar,clock=lambda:datetime.now(timezone.utc))
                ensemble_results.append({k:ensemble.get(k) for k in ('symbol','status','model_id','asof','forward_decision_saved')})
            except Exception as exc:
                errors.append(f"ETF ensemble {symbol}: {type(exc).__name__}: {str(exc)[:120]}")
                store.set_state(latest_key(symbol),{'symbol':symbol,'status':'blocked','checked_at':datetime.now(timezone.utc).isoformat(),
                                                    'reason':str(exc)[:180],'research_only':True,'paper_qualified':False})
    for i, result in enumerate(valid, 1):
        result["rank"] = i
        store.add_research(result)
        store.add_experiment(period, result)
    if period == "daily":
        # Daily adaptation uses ONLY newly computed training-fold scores and
        # the earliest 55% of the real price series. Never optimize on OOS.
        # New challengers start collecting forward observations NEXT session.
        if record_forward:
            try:
                # Keep the registered universe fixed; existing forward observations continue.
                from .adaptive import LATEST_KEY
                count=len(registered_candidates(store))
                learning_report={'date':research_date.isoformat(),'status':'REGISTRY_FROZEN',
                                 'strategy_count_before':count,'strategy_count_after':count,
                                 'proposals_screened':0,'accepted':None,'paper_eligible':False,
                                 'reason':'Operator requested no new strategy variants; existing strategies continue evaluation.'}
                store.set_state(LATEST_KEY,learning_report)
            except (ValueError, TypeError, KeyError, RuntimeError) as exc:
                errors.append(f"Adaptive learning: {type(exc).__name__}: {str(exc)[:120]}")
        store.set_state("shadow_leaders", store.shadow_leaders(min_observations=60, limit=30))
        if training_counts:
            from .stress_review import drain
            from .research_runtime import enrich_rows, weekly_review
            from .market_state import walk_forward
            from .market_freshness import refresh, completed_session
            drain(store)
            try:
                from .research_calendar import market_calendar
                expected=completed_session(market_calendar(broker,now),now)
                market_state_recovery=refresh(store,broker,now,data,expected)
            except Exception as exc:
                errors.append('Market fingerprint: '+type(exc).__name__)
                store.set_state('market-state:error:v3',{'at':now.isoformat(),'type':type(exc).__name__,'status':'stale'})
            try:
                comparison=walk_forward(data,max_decisions=60)
                store.set_state('market-state:comparison:v3',comparison)
            except (ValueError,KeyError,IndexError) as exc:
                errors.append('Market comparison: '+str(exc)[:120])
            weekly_review(store,enrich_rows(store,store.strategy_dashboard(SYMBOLS,registered_candidates(store))),now)
            # Reporting-only snapshot. Never available to optimization or
            # recorded during retrospective catchup.
            if record_forward:
                try:
                    from .progress import save_quality_snapshot
                    save_quality_snapshot(store, research_date)
                except (ValueError, TypeError, KeyError) as exc:
                    errors.append('Research score snapshot: '+type(exc).__name__)

    store.event("research_cycle", {"period": period, "idea": idea["title"],
                                  "scored": len(valid), "errors": errors,
                                  "data_health": data_health})
    return {"period": period, "idea": idea["title"], "scored": len(valid),
            "market_state_recovery": market_state_recovery,
            "macro_context": macro_summary if period == "daily" else None,
            "etf_history_refresh": etf_history_refresh if period == "daily" else None,
            "variants_evaluated":len(idea["candidates"])*len(valid),
            "market_matching":matching_results,
            "etf_ensembles":ensemble_results,
            "forward_observations": shadow_activity, "data_health": data_health,
            "adaptive_learning": learning_report,
            "leader": valid[0]["strategy_key"],
            "research_qualified":sum(bool(item["passed_research_gates"]) for item in valid),
            "final_stress_simulations":max(item["robustness"]["simulations"] for item in valid),
            "errors": errors}

def schedule(now):
    """After-close daily scoring uses completed IEX bars with a delay buffer."""
    et, ct = now.astimezone(ET), now.astimezone(CT)
    trading_day = et.weekday() < 5
    return {"hourly": trading_day and (9, 35) <= (et.hour, et.minute) <= (16, 35),
            "midday": trading_day and (12, 0) <= (ct.hour, ct.minute) <= (15, 55),
            "daily": trading_day and (et.hour, et.minute) >= (16, 45),
            "paper": trading_day and (12, 0) <= (et.hour, et.minute) <= (15, 30)}

def tick(now=None):
    supplied_now=now
    now = now or datetime.now(timezone.utc)
    plan, store = schedule(now), Storage()
    try:
        store.set_state("scheduler_heartbeat", {"started_at": now.isoformat()})
    except Exception as exc:
        logger.error("midas_scheduler status=unavailable error_type=%s", type(exc).__name__)
        raise
    # Real-time public discovery must not depend on Alpaca or full-registry
    # research readiness. Explicit dated replay never polls current sources.
    outcomes=[]
    if supplied_now is None:
        try:
            from .early_contracts import scan
            from .experimental_funds import COMPANIES
            public_scan=scan(store,datetime.now(timezone.utc),COMPANIES)
            if public_scan['status'] not in ('outside_window','already_running_or_complete'):
                outcomes.append({'job':'early-disclosure',**public_scan})
        except Exception as exc:
            outcomes.append({'job':'early-disclosure','status':'failed','error_type':type(exc).__name__})
    from .research_calendar import market_calendar,admit,slot as research_slot
    try:
        calendar=market_calendar(Alpaca(),now)
        plan,previous_session=admit(plan,calendar,now)
    except Exception as exc:
        store.set_state('scheduler_heartbeat',{'started_at':now.isoformat(),
            'finished_at':datetime.now(timezone.utc).isoformat(),'calendar_status':'unavailable',
            'error_type':type(exc).__name__})
        return {'timestamp':now.isoformat(),'jobs':outcomes,'schedule':{k:False for k in plan},
                'error':'Exchange calendar unavailable; new research and paper execution not admitted'}
    # Opening fills run before research and independently of hourly slots.
    if supplied_now is None:
        try:
            from .experimental_funds import record_quant_open
            result=record_quant_open(store,Alpaca(),datetime.now(timezone.utc),calendar)
            if result['status'] in ('completed','awaiting_open_prices'):outcomes.append({'job':'funds:quant-open',**result})
        except Exception as exc:
            logger.warning('midas_etf_open status=failed error_type=%s',type(exc).__name__)
            outcomes.append({'job':'funds:quant-open','status':'failed','error_type':type(exc).__name__})
    jobs = []
    # Recover missed after-close research without inventing historical signals.
    # Backtests can catch up. Forward observations must start in real time.
    if now.astimezone(ET).weekday() < 5 and not plan["daily"]:
        if previous_session:
            jobs.append(('daily_catchup',previous_session.replace('-','')))
    if plan["hourly"]:
        jobs.append(("hourly", research_slot(now)))
    if plan["midday"]:
        jobs.append(("midday", now.astimezone(CT).strftime("%Y%m%d")))
    if plan["daily"]:
        jobs.append(("daily", now.astimezone(CT).strftime("%Y%m%d")))
    for period, slot in jobs:
        catchup = period == "daily_catchup"
        period = "daily" if catchup else period
        key = daily_job_key(slot) if period == 'daily' else f"research:{period}:{slot}"
        if not store.claim_job(key):
            outcomes.append({"job": key, "status": "already_running_or_complete"})
            continue
        try:
            result = (run_research(period, now, record_forward=False) if catchup
                      else run_research(period, now))
            if catchup:
                result["catchup"] = True
                result["forward_signals_recorded"] = False
            store.complete_job(key, "completed", result)
            logger.info("midas_research_job key=%s status=completed scored=%s qualified=%s error_count=%s",
                        key, result.get("scored", 0), result.get("research_qualified", 0),
                        len(result.get("errors", [])))
            outcomes.append({"job": key, "status": "completed", "result": result})
        except Exception as exc:
            logger.error("midas_research_job key=%s status=failed error_type=%s",
                         key, type(exc).__name__)
            store.complete_job(key, "failed", {"error": str(exc)[:200]})
            outcomes.append({"job": key, "status": "failed", "error": str(exc)[:200]})
    # The shared job lease deduplicates cron, startup and manual checks.
    if plan['daily'] or plan['hourly']:
        try:
            from .experimental_funds import run_job
            outcomes.append({'job':'funds:forward',**run_job(store=store)})
        except Exception as exc:
            outcomes.append({'job':'funds:forward','status':'failed','error_type':type(exc).__name__})
    # The market fingerprint is descriptive. Its refresh is independent of
    # full-registry scoring, broker reconciliation, and fund decisions.
    if plan['daily'] or plan['hourly'] or plan['midday']:
        try:
            from .market_freshness import repair_if_stale
            repair=repair_if_stale(store,Alpaca(),calendar,now)
            if repair['status'] not in ('current','newer_snapshot','awaiting_retry_or_exhausted'):
                outcomes.append({'job':'market-fingerprint',**repair})
        except Exception as exc:
            outcomes.append({'job':'market-fingerprint','status':'failed','error_type':type(exc).__name__})
    # A separate forward-only contract research cohort; no existing fund
    # weights or portfolio state can be changed by this scorer.
    if plan['daily'] and supplied_now is None:
        try:
            from .contract_information import run_step as contract_score
            from .experimental_funds import COMPANIES
            actual=datetime.now(timezone.utc)
            if actual.astimezone(ET).date()==now.astimezone(ET).date():
                result=contract_score(store,Alpaca(),calendar,actual,COMPANIES)
                if result['status'] not in ('already_saved','already_running_or_complete','outside_close_window'):
                    outcomes.append({'job':'early-contract-score',**result})
        except Exception as exc:
            outcomes.append({'job':'early-contract-score','status':'failed','error_type':type(exc).__name__})
    # What became public overnight, read before the open. It changes no fund.
    if supplied_now is None:
        try:
            from .experimental_funds import overnight
            result=overnight(store,Alpaca(),calendar,datetime.now(timezone.utc))
            if result['status'] not in ('outside_window','already_running_or_complete','already_saved','waiting_for_close'):
                outcomes.append({'job':'funds:overnight',**result})
        except Exception as exc:
            outcomes.append({'job':'funds:overnight','status':'failed','error_type':type(exc).__name__})
    # v5: isolated keys, leases and ledgers; no broker orders. It runs both main funds.
    # Runs after the committed fund sessions it reads. Dated replay never enters.
    if supplied_now is None:
        try:
            from .v5.jobs import tick as v5_tick
            outcomes.extend(v5_tick(store,Alpaca(),calendar))
        except Exception as exc:
            outcomes.append({'job':'v5','status':'failed','error_type':type(exc).__name__})
    # Bounded archive research, after primary fund work, separately leased.
    # No synthetic historical events enter prospective ledgers.
    if plan['daily']:
        try:
            from .alternative_history import run_step
            from .alternative_ingestion import sec_agent
            if '@' in sec_agent():
                actual=datetime.now(timezone.utc)
                if actual.astimezone(ET).date()==now.astimezone(ET).date():
                    outcomes.append({'job':'funds:archive',**run_step(store,Alpaca(),actual)})
        except Exception as exc:
            outcomes.append({'job':'funds:archive','status':'failed','error_type':type(exc).__name__})
    # Zero broker orders unless BOTH explicit environment flags are enabled.
    # Once enabled, broker-idempotent intent keys prevent duplicate daily orders.
    if plan["paper"]:
        try:
            outcome = paper_cycle(now)
            if outcome["status"] != "disabled":
                outcomes.append({"job":"paper", **outcome})
        except Exception as exc:
            outcomes.append({"job":"paper", "status":"failed", "error":str(exc)[:200]})
    from .stress_review import drain
    try:
        counts=store.stress_status()['counts']
        if counts.get('pending',0) or counts.get('running',0):
            reviewed=drain(store,cpu_seconds=2.,max_tasks=10)
            outcomes.append({'job':'daily_stress_queue','status':'completed','result':reviewed})
    except Exception as exc:
        outcomes.append({'job':'daily_stress_queue','status':'failed','error_type':type(exc).__name__})
    store.set_state("scheduler_heartbeat", {"started_at": now.isoformat(),
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "outcomes": [{"job": o["job"], "status": o["status"]} for o in outcomes]})
    return {"timestamp": now.isoformat(), "jobs": outcomes, "schedule": plan}



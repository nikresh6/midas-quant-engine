"""Integrate immutable reporting evidence without influencing selection gates."""
from datetime import datetime, timezone
import numpy as np
from .core import backtest, signal, metrics, Strategy
from .evidence import data_fingerprint
from .learning import entry_indices
from .research_score import summarize, retirement_candidates
from .benchmark import compare_holdout, align_spy_bars
from .window_validation import historical_window_evidence
from .data_catalog import catalog_summary, long_history_summary


def frozen_count(store, symbol, period, bars):
    key=f'research-boundary:v3:{period}:{symbol}'
    boundary=store.get_state(key)
    if not boundary:
        count=int(len(bars)*.55)
        boundary={'training_end':bars[count-1]['t'],'first_bar':bars[0]['t'],'count':count}
        store.state_once(key,boundary)
        boundary=store.get_state(key)
    dates=[b['t'] for b in bars]
    if boundary['first_bar']!=dates[0] or boundary['training_end'] not in dates:
        raise ValueError('Frozen research history changed; reviewed new cohort required')
    count=dates.index(boundary['training_end'])+1
    if count>int(len(bars)*.55):
        raise ValueError('Frozen boundary no longer contained in first 55 percent')
    return count


def audit_evaluation(store, result, bars, spy_bars=None):
    trials=(result.get('optimization') or {}).get('trials') or []
    prices=np.array([float(b['c']) for b in bars])
    spy_prices=align_spy_bars(bars,spy_bars)
    count=(result.get('optimization') or {}).get('training_prices')
    if not trials or count is None:
        return
    lower=count-1
    audit_key=f"research-audit-input:v1:{result['period']}:{result['symbol']}"
    audit_identity={'asset':data_fingerprint(bars),'spy':data_fingerprint(spy_bars) if spy_bars else None,
                    'training_count':count,'trials':[[t['family'],t['fast'],t['slow'],t['training_robustness']['passed']] for t in trials]}
    if store.get_state(audit_key)==audit_identity:return
    dates=[b['t'][:10] for b in bars[1:]]
    # Shared causal state masks are computed once per asset, not per variant.
    previous=prices[:-1]
    mean=np.full(len(previous),np.nan)
    vol=np.full(len(previous),np.nan)
    for t in range(200,len(previous)):
        mean[t]=np.mean(prices[t-199:t+1])
        vol[t]=np.std(prices[t-19:t+1]/prices[t-20:t]-1)*np.sqrt(252)
    stress_coverage=[]
    for trial in trials:
        s=Strategy(trial['name'],trial['family'],trial['fast'],trial['slow'])
        key=f"{result['symbol']}:{s.family}:{s.fast}:{s.slow}"
        held=signal(s,prices)[:-1]
        net=backtest(s,prices)
        regimes=[]
        for label,mask in [('Uptrend',(previous>mean)&(vol<=.25)),
                           ('Defensive trend',(previous<=mean)&(vol<=.25)),
                           ('Elevated volatility',vol>.25)]:
            use=mask & (np.arange(len(net))>=lower)
            values=net[use]
            regimes.append({'name':label,'bars':len(values),'metrics':metrics(values) if len(values)>=30 else None,
                            'independent':False,'scope':'reporting-only reused holdout'})
        # All candidates get their OWN same-window, after-cost ETF and SPY
        # comparisons, regardless of the training-selected winner.
        # This is reporting-only and must not tune held-out parameters.
        benchmark=compare_holdout(net,prices,spy_prices,lower)
        quality=summarize(net[lower:],int(np.count_nonzero(entry_indices(held)>=lower)),regimes,
                          trial['training_robustness']['passed'],benchmark=benchmark)
        # A bounded multi-horizon audit is reporting-only. No sampled holdout
        # value may enter the optimizer, score weights, or forward ledger.
        # Hourly calls omit this extra CPU work; one daily audit is sufficient.
        if result['period']=='daily':
            quality['historical_windows']=historical_window_evidence(
                prices,net,held,lower,[b['t'] for b in bars],spy_prices=spy_prices)
        store.record_evidence(key,result['period'],result['asof'],result['data_fingerprint'],quality)
        if result['period']=='daily':
            train_held=held[:lower]
            counts={'training_returns':len(net[:lower]),'training_entries':len(entry_indices(train_held)),
                    'active_training_bars':int(np.count_nonzero(train_held))}
            minimums={'training_returns':90,'training_entries':5,'active_training_bars':20}
            missing=[f'{k.replace("_"," ")}: {counts[k]} < {v}' for k,v in minimums.items() if counts[k]<v]
            eligible=not missing
            stress_coverage.append({'strategy_key':key,'eligible':bool(eligible),
                'counts':counts,'minimums':minimums,
                'reason':'Eligible' if eligible else '; '.join(missing)})
            if eligible:
                store.enqueue_stress(key,data_fingerprint(bars[:count])+':frozen-training',net[:lower],int(trial['informative']))

    if result['period']=='daily':store.set_state('stress-coverage:v3:'+result['symbol'],stress_coverage)
    store.set_state(audit_key,audit_identity)


def research_classification(row):
    """Reporting only: never authorizes trades or changes model selection."""
    q=row.get('research_quality') or {}
    f=row.get('forward') or {}
    h=q.get('historical') or {}
    if q.get('status')=='Retired':return 'Archived'
    if (q.get('effective_observations',0)<60 or q.get('trades',0)<10 or
            f.get('observations',0)<60 or f.get('active_sessions',0)<20):return 'Developing'
    etf=(q.get('benchmark') or {}).get('etf') or {}
    spy=(q.get('benchmark') or {}).get('spy') or {}
    values=(etf.get('annualized_excess_return'),spy.get('annualized_excess_return'),
            f.get('excess_total_return'),f.get('sharpe'),h.get('sharpe'))
    if any(v is None for v in values):return 'Developing'
    if all(v>0 for v in values):return 'Promising'
    if all(v<0 for v in values):return 'Weak'
    return 'Developing'


def enrich_rows(store, rows):
    qualities=store.quality_summaries()
    retired=store.get_state('retirement:keys:v3') or []
    provenance=store.get_state('adaptive:variants:v1') or []
    for row in rows:
        q=qualities.get(row['key'])
        if q:
            q=dict(q)
            q['forward_sessions']=int((row.get('forward') or {}).get('observations') or 0)
            if q['effective_observations']>=252 and q['trades']>=30 and q['regime_coverage']>=3 and q['forward_sessions']>=60:
                q['status']='Established'
                q['confidence']='Supported'
            if row['key'] in retired:
                q['status']='Retired'
            row['research_quality']=q
        variant=next((v for v in provenance if (v['family'],v['fast'],v['slow'])==(row['family'],row['fast'],row['slow'])),None)
        row['classification']=research_classification(row)
        row['lineage']=variant
        from .provenance import metadata
        row['provenance']=metadata(row,variant)
    return rows


def weekly_review(store, rows, now):
    iso=now.isocalendar()
    key=f'retirement:review:{iso.year}-{iso.week}:v3'
    previous=store.get_state(key)
    if previous:
        return previous
    keys=retirement_candidates(rows)
    report={'reviewed_at':now.isoformat(),'retired':keys,'maximum':10,
            'reason':'Require weak historical and >=120 weak forward sessions; protect profitable niches'}
    old=store.get_state('retirement:keys:v3') or []
    store.set_state('retirement:keys:v3',list(dict.fromkeys(old+keys)))
    store.state_once(key,report)
    return report


def operations(store):
    import os,resource,time
    from .paper import enabled
    from .paper_policy import approval_valid
    usage=resource.getrusage(resource.RUSAGE_SELF)
    memory=int(usage.ru_maxrss if __import__('sys').platform=='darwin' else usage.ru_maxrss*1024)
    try:
        db=store.resource_usage()
    except Exception:
        db={'bytes':None,'method':'unavailable','provider_quota':None}
    return {'checked_at':datetime.now(timezone.utc).isoformat(),
            'backend':{'status':'responding','provider':'Render','commit':os.getenv('RENDER_GIT_COMMIT')},
            'frontend':{'status':'Client must probe current frontend; backend cannot verify Netlify deployment'},
            'process':{'peak_memory_bytes':memory,'cpu_seconds':usage.ru_utime+usage.ru_stime,
                       'cpu_utilization_percent':None,'provider_cpu_limit':None,'provider_memory_limit':None},
            'database':db,'macro_coverage':catalog_summary(store),
            'etf_history_coverage':long_history_summary(store),
            'macro_analogues':store.get_state('macro-analogue:latest:v3'),
            'paper':{'orders_enabled':enabled() and approval_valid(store.get_state('paper-execution:approval:v1')),'kill_switch':os.getenv('MIDAS_PAPER_KILL_SWITCH','false').lower()=='true',
                     'qualification_sessions_required':60,'live_money_supported':False}}

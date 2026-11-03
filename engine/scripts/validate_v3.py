"""Reproduce research on locally ingested real data; never submits orders."""
import argparse,json,time,resource
from datetime import datetime,timezone
from midas.storage import Storage
from midas.research import all_candidates
from midas.pipeline import evaluate,SYMBOLS
from midas.research_runtime import audit_evaluation,enrich_rows,operations
from midas.market_state import historical_twins,walk_forward
from midas.stress_review import drain


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output-dir',required=True);args=parser.parse_args()
    from pathlib import Path
    output=Path(args.output_dir);output.mkdir(parents=True,exist_ok=True)
    store=Storage();data={s:store.get_state('long-history:v3:'+s)['bars'] for s in SYMBOLS}
    timings={};start=time.perf_counter();cpu=time.process_time()
    for symbol,bars in data.items():
        before=time.perf_counter();used=time.process_time()
        key='local-validation:daily:'+symbol
        if store.claim_job(key):
            try:
                result=evaluate(symbol,bars,{'candidates':all_candidates()},'daily',200)
                result['source']='Yahoo Finance via yfinance; adjusted actual ETF history, independently unverified'
                result['data_coverage']['feed']='Yahoo Finance (actual ETF)'
                result['data_coverage']['requested_start']=bars[0]['t']
                store.add_research(result);store.add_experiment('daily',result)
                audit_evaluation(store,result,bars)
                store.complete_job(key,'completed',{'scored':1,'variants_evaluated':len(all_candidates()),'context':'LOCAL VALIDATION, no broker or forward signals'})
            except Exception as exc:
                store.complete_job(key,'failed',{'error':type(exc).__name__})
                raise
        timings[symbol]={'wall_seconds':time.perf_counter()-before,'cpu_seconds':time.process_time()-used,'bars':len(bars)}
        print(symbol,timings[symbol],flush=True)
    before=time.perf_counter();used=time.process_time()
    twins,model=historical_twins(data)
    store.set_state('market-state:latest:v3',twins);store.state_once('market-state:model:v3',model)
    timings['twins']={'wall_seconds':time.perf_counter()-before,'cpu_seconds':time.process_time()-used}
    before=time.perf_counter();used=time.process_time()
    baseline=walk_forward(data)
    (output/'market-matching-baselines.json').write_text(json.dumps(baseline,indent=2))
    timings['walk_forward']={'wall_seconds':time.perf_counter()-before,'cpu_seconds':time.process_time()-used}
    queue_before=store.stress_status()['counts']
    stress=drain(store,cpu_seconds=20,max_tasks=5)
    timings['stress']=stress
    report={'context':'Local real-vendor-data validation. Not Render benchmark or approved performance.',
            'timings':timings,'wall_seconds':time.perf_counter()-start,'cpu_seconds':time.process_time()-cpu,
            'peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            'queue_before':queue_before,'queue_after':store.stress_status()['counts'],
            'database':store.resource_usage(),'orders_submitted':0,'forward_sessions_created':0,
            'variants':len(all_candidates()),'etf_variant_pairs':len(all_candidates())*5,
            'render_015_cpu_projection_seconds':(time.process_time()-cpu)/.15,
            'projection_note':'CPU share scaling estimate only; provider contention, IO and throttling unmeasured'}
    (output/'benchmarks.json').write_text(json.dumps(report,indent=2))
    (output/'historical-twins.json').write_text(json.dumps(twins,indent=2))
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()

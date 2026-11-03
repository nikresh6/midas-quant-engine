"""Complete the remaining eligible local queue and measure actual CPU/RSS."""
import argparse,json,time,resource
from pathlib import Path
from midas.storage import Storage
from midas.stress_review import drain
p=argparse.ArgumentParser();p.add_argument('--output',required=True);args=p.parse_args()
s=Storage();before=s.stress_status();cpu=time.process_time();wall=time.perf_counter()
r=drain(s,cpu_seconds=60,max_tasks=405)
after=s.stress_status();report={'before':before['counts'],'after':after['counts'],
 'review':r,'cpu_seconds':time.process_time()-cpu,'wall_seconds':time.perf_counter()-wall,
 'peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
 'render_015_cpu_projection_seconds':(time.process_time()-cpu)/.15,
 'completed_simulations':sum(t.get('result',{}).get('simulations',0) for t in after['tasks']),
 'scope':'All eligible frozen training samples. Not untouched qualification.',
 'total_candidate_pairs':105,'eligible_tasks':sum(after['counts'].values()),
 'ineligible_pairs':105-sum(after['counts'].values()),'orders':0}
Path(args.output).write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))

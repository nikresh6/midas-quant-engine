"""Evaluate actual connector responses without broker or production state access."""
import json,sys,hashlib,time
from pathlib import Path
from midas.matching import evaluate
def run(folder,output):
    latest=json.loads((folder/'latest-sip.json').read_text())
    results={}
    for symbol in ('SPY','QQQ','IWM','TLT','GLD'):
        old=json.loads((folder/f'sip-{symbol}.json').read_text())
        merged={b['timestamp']:b for b in old['bars'][symbol]+latest['bars'][symbol]}
        bars=[{'t':k,'c':v['close']} for k,v in sorted(merged.items())]
        start=time.monotonic()
        r=evaluate(bars)
        r['input_sha256']=hashlib.sha256(json.dumps(bars,sort_keys=True).encode()).hexdigest()
        r['elapsed_seconds']=time.monotonic()-start
        r['forward']={'sessions':0,'active_sessions':0,'required':60,'metrics':None,'eligible':False}
        r['readiness']={'ready':False,'blockers':[
            *([] if r['historical_gates_passed'] else ['Historical gates failed']),
            'Need 60 independent forward sessions and passing forward metrics',
            'Independent price-adjustment verification required',
            'Paper execution remains frozen until broker reconciliation is verified']}
        results[symbol]=r
        print(symbol,r['historical'],r['gates'],flush=True)
    payload={'asof':'2026-10-30','source':'Actual Alpaca SIP connector responses; adjustment and cross-vintage consistency unverified',
             'forward_sessions_created':0,'orders_submitted':0,'results':results}
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(payload,indent=2,allow_nan=False)+'\n')
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))

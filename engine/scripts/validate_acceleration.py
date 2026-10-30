"""Run a diagnostic on actual Alpaca connector JSON. Never writes engine state.

Usage: PYTHONPATH=engine python engine/scripts/validate_acceleration.py INPUT_DIR OUTPUT_JSON
INPUT_DIR holds sip-{SYMBOL}.json and latest-sip.json retrieved from the connector.
Connector adjustment is unknown; outputs cannot qualify an investment strategy.
"""
import sys,json,hashlib
from pathlib import Path
from datetime import date
import numpy as np
from midas.pipeline import evaluate
from midas.core import signal,backtest,TRAIN_SHARE
from midas.research import daily_idea

def paired_excess(candidate,control):
    diff=candidate-control
    rng=np.random.default_rng(20261030)
    draws=[]
    for _ in range(40):
        starts=rng.integers(0,len(diff)-10+1,size=(250,int(np.ceil(len(diff)/10))))
        indexes=(starts[:,:,None]+np.arange(10)).reshape(250,-1)[:,:len(diff)]
        draws.extend((diff[indexes].mean(axis=1)*252).tolist())
    return {'simulations':10000,'block_size':10,'seed':20261030,
            'annualized_mean_excess_p05':float(np.quantile(draws,.05)),
            'annualized_mean_excess_p95':float(np.quantile(draws,.95))}

def run(folder,output):
    latest=json.loads((folder/'latest-sip.json').read_text())
    results=[]
    idea=daily_idea(date(2026,10,30))
    for symbol in ('SPY','QQQ','IWM','TLT','GLD'):
        old=json.loads((folder/f'sip-{symbol}.json').read_text())
        merged={b['timestamp']:b for b in old['bars'][symbol]+latest['bars'][symbol]}
        bars=[{'t':k,'c':v['close']} for k,v in sorted(merged.items())]
        r=evaluate(symbol,bars,idea,'daily',10000)
        chosen=next(s for s in idea['candidates'] if (s.fast,s.slow)==(r['fast'],r['slow']))
        p=np.array([b['c'] for b in bars]);lower=int(len(p)*TRAIN_SHARE)-1
        pos=np.zeros(len(p))
        for t in range(chosen.slow-1,len(p)):pos[t]=p[t]/p[t-chosen.fast]-1>1e-12
        held=pos[:-1]
        control=held*(p[1:]/p[:-1]-1)-abs(np.diff(np.r_[0.,held]))*.0008
        matched=paired_excess(backtest(chosen,p)[lower:],control[lower:])
        results.append({'symbol':symbol,'bars':len(bars),'first':bars[0]['t'],'last':bars[-1]['t'],
            'data_sha256':hashlib.sha256(json.dumps(bars,sort_keys=True).encode()).hexdigest(),
            'block_horizon':r['fast'],'selection_status':r['selection_status'],
            'holdout_start':r['holdout_start'],'training_prices':r['optimization']['training_prices'],
            'training_score':r['selection_score_train'],'diagnostic_holdout':r['out_of_sample'],
            'candidate_turnover_oos':float(np.abs(np.diff(np.r_[0.,signal(chosen,p)[:-1]]))[lower:].sum()),
            'control_turnover_oos':float(np.abs(np.diff(np.r_[0.,held]))[lower:].sum()),
            'holdout_entries':r['holdout_entries'],'stress':r['robustness'],
            'gates':r['gates'],'diagnostic_gates_passed':r['passed_research_gates'],
            'paired_excess_vs_positive_momentum':matched,
            'qualification':'BLOCKED_UNVERIFIED_PRICE_ADJUSTMENT',
            'promotion':False})
    payload={'date':'2026-10-30','hypothesis':'acceleration',
        'data_source':'Actual Alpaca SIP connector daily closes, adjustment not exposed or independently verified',
        'selection':'first 55% only, fixed adjacent return blocks of 21/42/63 bars',
        'evaluation':'chronological final 45%, overlapping training-window checks, no parameter retuning',
        'independent_program_level_holdout':False,
        'holdout_caveat':'Historical holdout reused across daily research ideas; not fresh program-level evidence',
        'data_caveat':'Cached history through October 22 plus October 23-29 connector bars; adjustment and vintage consistency unverified',
        'new_independent_forward_sessions':0,
        'results':results}
    output.write_text(json.dumps(payload,indent=2)+'\n')
    print(json.dumps(results,indent=2))
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))

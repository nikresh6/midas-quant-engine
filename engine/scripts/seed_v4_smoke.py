"""Synthetic UI smoke fixture only; refuses production, never calls broker or source APIs."""
import os
from datetime import datetime,timezone
from pathlib import Path
from midas.storage import Storage
from midas import experimental_funds as funds, simulation as sim

def main():
    path=Path(os.environ.get('MIDAS_SQLITE_PATH','')).resolve()
    if os.environ.get('MIDAS_ENV')!='development' or os.getenv('TIDB_HOST') or not path.name.startswith('v4-smoke-') or path.exists():
        raise RuntimeError('Require a new isolated v4-smoke SQLite file and development environment')
    if any(os.getenv(k) for k in ('APCA_API_KEY_ID','APCA_API_SECRET_KEY')):raise RuntimeError('No broker credentials allowed')
    s=Storage();funds.initialize(s)
    first='2026-12-04';last='2026-12-07'
    now=datetime(2026,12,7,22,tzinfo=timezone.utc)
    for family in funds.FAMILY_KEYS:
        state=funds.initialize_family(s,family)
        event={'id':'fixture-contract','symbol':'RTX','source':'USAspending','title':'Synthetic fixture only',
               'amount':1000000,'event_date':first,'observed_at':'2026-12-04T22:00:00+00:00',
               'research_only':True,'assessment':None,'source_assessment':{'version':'alternative-alpha-v2',
                   'opportunity_score':None,'confidence_score':35,'risk_score':None,'coverage':0,
                   'status':'research_only','qualified':False,'blockers':['fixture only'],'parts':[]}}
        for ledger in (state['primary'],*state['shadows'].values()):
            sim.advance(ledger,first,{},now,'2026-12-03')
            sim.advance(ledger,last,{},now,first)
        bench=state['benchmark']
        marks={k:{'open':100.,'close':101.} for k in sim.benchmark_symbols(family)}
        sim.advance_benchmark(bench,family,first,marks,now,'2026-12-03')
        sim.advance_benchmark(bench,family,last,marks,now,first)
        state['last_session']=last;state['updated_at']=now.isoformat()
        if family=='alternative':
            state['events']=[event];state['sources']={'SEC 8-K':{'status':'partial','count':1,'note':'Synthetic fixture only'}}
            state['signals']=[{**event,'signal_id':event['id'],'decisions':{'alternative-primary':'research_only'}}]
        state['comparisons']={k:sim.compare(v,bench) for k,v in {state['primary']['strategy_id']:state['primary'],**state['shadows']}.items()}
        assert s.commit_fund_session(family,None,state,{'family':family,'session':last,'signals':state['signals'],'forward_evidence_delta':{},'ledgers':{}})
    print('Isolated synthetic smoke fixture created, not market evidence.')

if __name__=='__main__':main()

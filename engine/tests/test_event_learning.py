from midas.event_learning import initial,evaluate,track,utility,challenger_candidates
from midas.event_scoring import score_event,VERSION
from datetime import date

def test_no_premature_learning():
    s=initial()
    evaluate(s,'2026-12-04')
    assert s['challenger'] is None
    assert s['weights']['impact']==30

def test_weights_preserve_sum_and_bounds():
    for w in challenger_candidates(initial()['weights']):
        assert sum(w.values())==100 and min(w.values())>=5 and max(w.values())<=40

def test_frozen_challenger_cannot_use_training_observations():
    s=initial()
    s['challenger']={'frozen_on':'2026-12-04','rubric_version':VERSION,'weights':dict(s['weights']),'baseline':dict(s['weights'])}
    s['observations']=[{'observed_session':'2026-12-01','entry_session':'2026-12-02','parts':[],'excess':1.} for _ in range(100)]
    evaluate(s,'2026-12-10')
    assert s['challenger'] is not None and not s['reviews']

def test_observation_dedup_by_symbol():
    s=initial()
    event={'id':'a','symbol':'LMT','assessment':{'parts':[]}}
    track(s,[event,{**event,'id':'b'}],'2026-12-04')
    assert len(s['pending'])==1

def test_custom_weights_recorded():
    s=initial()
    w=dict(s['weights']);w['impact']+=5;w['source']-=5
    a=score_event({'source':'USAspending','amount':100000000,'event_date':'2026-12-04'},date(2026,12,4),weights=w,weight_version='trial')
    assert a['weight_version']=='trial' and a['parts'][0]['weight']==35

def test_nonoverlapping_cohorts():
    from midas.event_learning import independent_blocks
    rows=[{'entry_session':'2026-12-01','exit_session':'2026-12-07'},
          {'entry_session':'2026-12-01','exit_session':'2026-12-07'},
          {'entry_session':'2026-12-02','exit_session':'2026-12-08'},
          {'entry_session':'2026-12-08','exit_session':'2026-12-14'}]
    assert independent_blocks(rows)==[rows[0],rows[1],rows[3]]

def test_ineligible_event_cannot_be_learned_as_buy():
    parts=[{'key':k,'value':100} for k in initial()['weights']]
    assert utility([{'parts':parts,'eligible':False,'entry_session':'2026-12-01','excess':.2}],initial()['weights'])==(0.,0)

def test_old_rubric_preserved_but_not_training():
    from midas.event_learning import summary
    s=initial()
    s['observations']=[{'id':'old','entry_session':'2026-12-01','exit_session':'2026-12-07','rubric_version':'event-score-v1','excess':.2,'parts':[]}]
    evaluate(s,'2026-12-08')
    assert len(s['observations'])==1
    assert summary(s)['resolved']==0 and summary(s)['all_resolved']==1

def test_horizons_resolve_prospectively():
    from datetime import datetime,timezone,timedelta
    from midas.event_learning import resolve
    sessions=[str(date(2026,10,1)+timedelta(days=i)) for i in range(30)]
    class Broker:
        def get(self,path,**kwargs):
            if path=='/v2/calendar':return [{'date':d} for d in sessions]
            return {'bars':{s:[{'t':d+'T00:00:00Z','o':100,'c':110 if s=='LMT' else 100} for d in sessions] for s in ('LMT','SPY')}}
    s=initial()
    track(s,[{'id':'a','symbol':'LMT','assessment':{'parts':[],'version':VERSION,'score':43}}],sessions[0])
    resolve(s,Broker(),date.fromisoformat(sessions[-1]),datetime(2026,10,30,23,tzinfo=timezone.utc))
    assert not s['pending'] and len(s['observations'])==1
    assert set(s['observations'][0]['outcomes'])=={'5','10','28'}
    assert s['observations'][0]['entry_session']==sessions[1]
    assert s['observations'][0]['outcomes']['28']['exit_session']==sessions[28]

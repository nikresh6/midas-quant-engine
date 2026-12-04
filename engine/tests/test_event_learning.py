from midas.event_learning import initial,evaluate,track,utility,challenger_candidates
from midas.event_scoring import score_event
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
    s['challenger']={'frozen_on':'2026-12-04','weights':dict(s['weights']),'baseline':dict(s['weights'])}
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

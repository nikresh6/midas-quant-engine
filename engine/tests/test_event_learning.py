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


from datetime import datetime,timezone
from midas import event_learning as learning

class LearningBroker:
    def __init__(self,fail=(),paginate=False):
        self.fail=set(fail);self.paginate=paginate;self.requests=[]
    def get(self,path,params,data=False):
        if path=='/v2/calendar':
            return [{'date':f'2026-12-{n:02}'} for n in (4,7,8,9,10,11)]
        self.requests.append(dict(params))
        symbols=params['symbols'].split(',')
        if self.fail.intersection(symbols):raise RuntimeError('provider failure')
        if self.paginate and 'page_token' not in params:
            return {'bars':{s:[{'t':'2026-12-07T00:00:00Z','o':100}] for s in symbols},'next_page_token':'next'}
        return {'bars':{s:([{'t':'2026-12-07T00:00:00Z','o':100}] if not self.paginate else [])+
                        [{'t':'2026-12-11T00:00:00Z','c':110 if s!='SPY' else 105}] for s in symbols}}

def pending(symbol,session='2026-12-04'):
    return {'id':symbol,'symbol':symbol,'observed_session':session,'parts':[]}

def resolve_fixture(state,broker):
    learning.resolve(state,broker,date(2026,12,11),datetime(2026,12,11,22,tzinfo=timezone.utc))

def test_learning_resolves_paginated_prices_and_preserves_immature_events():
    state=initial()
    state['pending']=[pending('AAA'),pending('BBB','2026-12-09')]
    broker=LearningBroker(paginate=True)
    resolve_fixture(state,broker)
    assert len(broker.requests)==2
    assert broker.requests[1]['page_token']=='next'
    assert len(state['observations'])==1
    assert state['observations'][0]['entry_session']=='2026-12-07'
    assert state['observations'][0]['exit_session']=='2026-12-11'
    assert state['observations'][0]['excess']>0
    assert state['pending']==[pending('BBB','2026-12-09')]
    assert state['last_resolution']['resolved']==1

def test_learning_isolates_failed_batches(monkeypatch):
    monkeypatch.setattr(learning,'BAR_BATCH_SIZE',1)
    state=initial()
    state['pending']=[pending('AAA'),pending('BBB')]
    resolve_fixture(state,LearningBroker(fail={'AAA'}))
    assert [x['id'] for x in state['observations']]==['BBB']
    assert state['pending']==[pending('AAA')]
    assert state['last_resolution']['failed_batches']==1

def test_learning_counts_expired_unresolved_events():
    state=initial()
    state['pending']=[pending('AAA','2026-10-01')]
    broker=LearningBroker()
    resolve_fixture(state,broker)
    assert not broker.requests and not state['pending']
    assert learning.summary(state)['expired_unresolved']==1
    assert not state['observations']

def test_learning_rotates_bounded_batches(monkeypatch):
    monkeypatch.setattr(learning,'BAR_BATCH_SIZE',1)
    monkeypatch.setattr(learning,'MAX_BAR_BATCHES',1)
    state=initial()
    state['pending']=[pending('AAA'),pending('BBB')]
    broker=LearningBroker(fail={'AAA'})
    resolve_fixture(state,broker)
    assert state['last_resolution']['deferred_symbols']==1
    resolve_fixture(state,broker)
    assert [x['id'] for x in state['observations']]==['BBB']
    assert state['pending']==[pending('AAA')]

def test_learning_incomplete_page_is_not_evidence(monkeypatch):
    monkeypatch.setattr(learning,'MAX_BAR_PAGES',1)
    state=initial()
    state['pending']=[pending('AAA')]
    resolve_fixture(state,LearningBroker(paginate=True))
    assert state['pending']==[pending('AAA')]
    assert not state['observations']
    assert state['last_resolution']['failed_batches']==1

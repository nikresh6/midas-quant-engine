from datetime import datetime,date,timedelta,timezone
from copy import deepcopy
import numpy as np
from midas import forward_evidence as e, research_governance as g, simulation as sim, alternative_alpha as a

NOW=datetime(2026,12,8,22,tzinfo=timezone.utc)
DAY='2026-12-08'

def signal(id='x',**extra):
    return {'signal_id':id,'symbol':'XYZ','source':'SEC Form 4','observed_at':NOW.isoformat(),
            'source_assessment':{'version':a.VERSION,'source':'SEC Form 4','scored_on':DAY,
               'historical_reconstruction':False,'qualified':False,'parts':[]},**extra}

def test_all_events_admitted_and_historical_excluded(monkeypatch):
    state=e.initial()
    rows=e.admit(state,[signal(),signal('unscored',source_assessment=None,research_only=True),
                         signal('historical',historical_only=True)],DAY,NOW)
    assert [r['status'] for r in rows]==['admitted','admitted','invalid_excluded']
    assert e.admit(state,[signal()],DAY,NOW)==[]
    assert e.summary(state)['sources']['SEC Form 4']['horizons']['60']['pending']==2

def test_capacity_reported(monkeypatch):
    monkeypatch.setattr(e,'MAX_PENDING',1)
    state=e.initial()
    rows=e.admit(state,[signal(),signal('b')],DAY,NOW)
    assert rows[-1]['status']=='capacity_excluded'
    assert state['counts']['capacity_excluded']==1

class Broker:
    def __init__(self,days,missing=None):self.days=days;self.missing=missing
    def get(self,path,params=None,**kwargs):
        if path=='/v2/calendar':return [{'date':d} for d in self.days]
        return {'bars':{s:[{'t':d+'T05:00:00Z','o':100.,'c':110. if s=='XYZ' else 101.} for d in self.days if not(s=='XYZ' and d==self.missing)]
                        for s in params['symbols'].split(',')}}

def test_outcomes_next_open_horizons_and_missing_prices():
    state=e.initial();e.admit(state,[signal()],DAY,NOW)
    days=[DAY,'2026-12-09','2026-12-10','2026-12-11','2026-12-14','2026-12-15']
    now=datetime(2026,12,15,22,tzinfo=timezone.utc)
    delta=e.resolve(state,Broker(days,missing=days[2]),now.date(),now)
    assert [r['horizon'] for r in delta['resolved']]==[1]
    assert state['pending'][0]['remaining']==[5,10,20,60]
    delta=e.resolve(state,Broker(days),now.date(),now)
    assert [r['horizon'] for r in delta['resolved']]==[5]
    r=delta['resolved'][0]
    assert r['entry_session']==days[1] and r['exit_session']==days[-1]
    assert r['excess_return']>0 and r['prospective']
    assert len(state['learning_rows'])==1
    assert not e.resolve(state,Broker(days),now.date(),now)['resolved']

def test_nonoverlap_and_ticker_dedup():
    rows=[]
    for i in range(3):
        rows.append({'symbol':'X','event_id':str(i),'entry_session':f'2026-12-0{i+1}','exit_session':f'2026-12-0{i+3}'})
    rows.append({**rows[0],'event_id':'duplicate'})
    assert len(g.independent_groups(rows))==1
    assert len(g.independent_groups(rows)[0])==1

def test_weight_gate_cannot_override_nonadjustable_blocker():
    source='USAspending'
    row={'source':source,'assessment':{'blockers':['risk_unavailable_or_elevated'],
        'parts':[{'key':k,'value':100} for k in a.POLICIES[source]],'source_provenance_score':90}}
    assert not g.eligible(row,a.POLICIES[source])
    row['assessment']['blockers']=['opportunity_below_threshold']
    assert g.eligible(row,a.POLICIES[source])

def fund_series(start,returns):
    f=sim.empty();value=10000.;days=[];d=start
    for r in [0.,*returns]:
        value*=1+r;days.append(str(d))
        f['history'].append({'session':str(d),'equity':value,'complete':True})
        d+=timedelta(days=1)
    f['valuation_complete']=True
    f['trades']=[{'side':'buy','session':d} for d in days[1:7]]
    return f,days

def test_fixed_portfolio_window_and_gap_fail_closed():
    rng=np.random.default_rng(3)
    r=rng.normal(.003,.0003,70).tolist();p=rng.normal(.0001,.0001,70).tolist()
    f,days=fund_series(date(2026,1,1),r);b,_=fund_series(date(2026,1,1),p)
    out=g.evaluate_window(f,b,b,days[0],days[-1],1)
    assert out['window_end']==days[60] and out['sessions']==60
    assert out['passed']
    f['history'][10]['gap_before']=True
    assert g.evaluate_window(f,b,b,days[0],days[-1],1)['status']=='session_gap'

def test_no_promotion_for_cash_or_insufficient_sample():
    f,days=fund_series(date(2026,1,1),[0.]*60);b,_=fund_series(date(2026,1,1),[.001]*60)
    f['trades']=[]
    assert not g.evaluate_window(f,b,b,days[0],days[-1],1)['passed']
    assert g.evaluate_window(f,b,b,days[0],days[30],1)['status']=='collecting'

def test_lifecycle_freezes_then_promotes_and_demotes(monkeypatch):
    ids=sim.SHADOWS['alternative'];f,days=fund_series(date(2026,1,1),[.001]*130)
    b=deepcopy(f);b['invested_session']=days[0]
    ledgers={k:deepcopy(f) for k in (sim.PRIMARY['alternative'],*ids)}
    state=g.initial()
    assert not g.review_portfolios(state,'alternative',ledgers,b,None,days[0])
    monkeypatch.setattr(g,'evaluate_window',lambda *args:{'status':'evaluated','passed':True,'excess_vs_passive':.1,'excess_vs_primary':.1})
    g.review_portfolios(state,'alternative',ledgers,b,None,days[60])
    assert all(r['status']=='promoted_research' for r in state['strategies'].values())
    assert all(r['cohort']['start']==days[60] for r in state['strategies'].values())
    monkeypatch.setattr(g,'evaluate_window',lambda *args:{'status':'evaluated','passed':False,'excess_vs_passive':-.1,'excess_vs_primary':-.1})
    g.review_portfolios(state,'alternative',ledgers,b,None,days[120])
    assert all(r['status']=='demoted_research' for r in state['strategies'].values())
    assert not g.summary(state)['primary_allocation_changed']

def test_historical_and_pre_freeze_observations_not_test_data():
    row={'source':'SEC Form 4','horizon':5,'prospective':True,'historical_only':False,
         'decision_session':'2026-01-01','entry_session':'2026-01-02','exit_session':'2026-01-08',
         'assessment':{'version':a.VERSION,'historical_reconstruction':False},
         'excess_return':.01,'net_return':.02,'benchmark_return':.01}
    assert len(g.usable_rows([row,{**row,'historical_only':True},{**row,'prospective':False}],
                            'SEC Form 4','2026-01-09'))==1
    assert g.usable_rows([row],'SEC Form 4','2026-01-07')==[]


def test_cohort_selection_is_independent_of_price_availability():
    cohorts={};rows=[]
    for i in range(3):
        decision=f'2026-01-0{i*2+1}';entry=f'2026-01-0{i*2+2}';exit=f'2026-01-0{i*2+3}'
        cohorts[decision]={'decision_session':decision,'entry_session':entry,'exit_session':exit,
                           'expected':1,'resolved':0 if i==0 else 1,'excluded':0,'expired':0}
        if i:rows.append({'decision_session':decision,'entry_session':entry,'exit_session':exit,'symbol':'X','event_id':str(i)})
    assert g.cohort_groups(cohorts,rows,'2025-12-31',2)==(None,'collecting')
    cohorts['2026-01-01']['expired']=1
    assert g.cohort_groups(cohorts,rows,'2025-12-31',2)==(None,'incomplete_admission_or_outcomes')

def test_frozen_predictions_stamped_and_no_posthoc_substitute():
    state=g.initial();source='SEC Form 4'
    w=dict(a.POLICIES[source])
    state['weight_models'][source]={'champion':w,'champion_id':'base','challenger':{'model_id':'next','baseline_id':'base',
                                      'weights':w,'frozen_on':'2026-12-07'}}
    sig=signal();sig['source_assessment'].update(blockers=[],source_provenance_score=95,
                                    parts=[{'key':k,'value':95} for k in w])
    g.stamp_predictions(state,[sig],DAY)
    row={'decision_session':DAY,'weight_predictions':sig['weight_predictions'],'net_return':.05,'benchmark_return':.01}
    challenger=state['weight_models'][source]['challenger']
    assert g.stamped_utilities([[row]],challenger)==([.04],[.04],1,1)
    row.pop('weight_predictions')
    assert g.stamped_utilities([[row]],challenger) is None


def test_matched_horizon_comparison_needs_every_horizon():
    state=e.initial()
    e.admit(state,[signal()],DAY,NOW)
    days=[DAY];d=date.fromisoformat(DAY)
    while len(days)<61:
        d+=timedelta(days=1)
        if d.weekday()<5:days.append(str(d))
    earlier=datetime.fromisoformat(days[20]+'T22:00:00+00:00')
    e.resolve(state,Broker(days[:21]),earlier.date(),earlier)
    assert e.summary(state)['matched_holding_periods']=={}
    final=datetime.fromisoformat(days[-1]+'T22:00:00+00:00')
    e.resolve(state,Broker(days),final.date(),final)
    g=e.summary(state)['matched_holding_periods']['SEC Form 4']['all']
    assert g['events']==1 and set(g['horizons'])=={'1','5','10','20','60'}
    assert g['horizons']['60']['excess_return']>0
    assert not state['pending']

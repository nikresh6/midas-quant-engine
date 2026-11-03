"""Synthetic unit fixtures verify integrity; never evidence of market performance."""
from datetime import datetime,timedelta,timezone
import json,sqlite3
import numpy as np
import pytest
from midas.storage import Storage
from midas.core import bootstrap_stress,Strategy
from midas.learning import walk_forward_optimize
from midas.research_runtime import frozen_count
from midas.research_score import effective_size,summarize,retirement_candidates
from midas.data_catalog import point_in_time,validate_observations,refresh_macro,RESTRICTED_SERIES
from midas.market_state import historical_twins,walk_forward,build,nearest


@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'v3.db'))
    return Storage()


def fixture(length=1100):
    rng=np.random.default_rng(20)
    dates=[];d=datetime(2018,1,1,tzinfo=timezone.utc)
    while len(dates)<length:
        if d.weekday()<5: dates.append(d.isoformat())
        d+=timedelta(days=1)
    return {s:[{'t':t,'c':float(v),'v':10000+i} for i,(t,v) in enumerate(zip(dates,100*np.exp(np.cumsum(rng.normal(.0002,.01,length)))))] for s in ['SPY','QQQ','IWM','TLT','GLD']}


def test_macro_release_time_and_vintage_are_required():
    rows=[{'date':'2020-01-01','value':100,'available_at':None,'vintage_verified':False},
          {'date':'2020-02-01','value':101,'available_at':'2020-03-14T13:30:00+00:00','vintage_verified':True}]
    assert point_in_time(rows,datetime(2020,3,14,13,29,tzinfo=timezone.utc)) is None
    assert point_in_time(rows,datetime(2020,3,14,13,30,tzinfo=timezone.utc))['value']==101
    with pytest.raises(ValueError): validate_observations([{'date':'2020-01-02','value':3,'available_at':'2020-01-01T00:00:00+00:00'}])


def test_restricted_sources_never_fetched(store):
    def fetch(series,start):
        assert series not in RESTRICTED_SERIES
        return {'id':series,'rows':[{'date':'2026-01-01','value':1}], 'downloaded_at':'2026-11-03T00:00:00+00:00'}
    values=refresh_macro(store,datetime(2026,11,3,tzinfo=timezone.utc),fetch)
    assert sum(v.get('status')=='blocked_rights_review' for v in values)==2


def test_repeated_windows_never_add_independent_evidence(store):
    r=np.random.default_rng(4).normal(.0002,.01,600)
    q=summarize(r,20,[],False)
    assert store.record_evidence('SPY:trend:20:80','daily','2026-11-02','same-input',q)
    assert not store.record_evidence('SPY:trend:20:80','daily','2026-11-02','same-input',q)
    assert store.quality_summaries()['SPY:trend:20:80']==q
    assert effective_size(np.zeros(600))==0
    assert 0<effective_size(r)<=60
    correlated=np.repeat(np.random.default_rng(2).normal(0,.01,60),10)
    assert effective_size(correlated)<=60


def test_frozen_boundary_cannot_absorb_new_holdout(store):
    b=fixture(1000)['SPY'];count=frozen_count(store,'SPY','daily',b)
    assert count==550
    assert frozen_count(store,'SPY','daily',fixture(1100)['SPY'])==count
    p=np.array([x['c'] for x in fixture(1100)['SPY']])
    candidate=Strategy('trend','trend',20,80)
    a=walk_forward_optimize([candidate],p,training_count=count)
    changed=p.copy();changed[count:]*=3
    b=walk_forward_optimize([candidate],changed,training_count=count)
    assert a==b
    with pytest.raises(ValueError):walk_forward_optimize([candidate],p,training_count=800)


def test_stress_queue_deduplicates_and_recovers_leases(store):
    returns=np.random.default_rng(4).normal(.0002,.01,120)
    assert store.enqueue_stress('SPY:trend:20:80','one',returns)
    assert not store.enqueue_stress('SPY:trend:20:80','one',returns)
    task=store.claim_stress();assert task
    assert not store.enqueue_stress('SPY:trend:20:80','two',returns)
    assert store.claim_stress() is None
    with store.connect() as db:
        db.execute("UPDATE stress_queue SET started_at='2000-01-01'")
    recovered=store.claim_stress();assert recovered['task_id']==task['task_id']
    summary=bootstrap_stress(returns,n=10000)
    store.finish_stress(recovered,summary=summary)
    assert 'returns' not in store.stress_status()['tasks'][0]
    assert store.stress_status()['counts']=={'completed':1}
    assert not store.enqueue_stress('SPY:trend:20:80','one',returns)
    assert store.enqueue_stress('SPY:trend:20:80','two',returns)


@pytest.mark.parametrize('bad',[np.ones(90)*-1,np.ones(90)*np.nan,[[.1]*90],np.ones(10)])
def test_stress_rejects_invalid_paths(bad):
    with pytest.raises(ValueError):bootstrap_stress(bad)


def test_bootstrap_uncertainty_and_seed_reproducibility():
    r=np.random.default_rng(5).normal(.0002,.01,150)
    a=bootstrap_stress(r,n=10000,seed=7);b=bootstrap_stress(r,n=10000,seed=7)
    assert a==b
    assert a['sharpe_p05']<a['sharpe_p95']
    assert 0<=a['probability_negative']<=1
    assert a['independent_observations_added']==0


def test_twins_separation_labels_and_frozen_scaler():
    data=fixture(1500);reports,model=historical_twins(data)
    dates,prices,items,meta=build(data)
    for symbol,report in reports.items():
        indices=[dates.index(m['date']) for m in report['matches']]
        assert all(abs(a-b)>=64 for i,a in enumerate(indices) for b in indices[i+1:])
        assert len(indices)==5
        assert all(m['outcome_known_by']<=model['training_end']<report['asof'] for m in report['matches'])
        assert all(0<m['similarity']<=100 for m in report['matches'])
        assert report['paper_selection_enabled'] is False
    changed=json.loads(json.dumps(data))
    for rows in changed.values():
        for b in rows[1100:]: b['c']*=2
    _,_,after,_=build(changed)
    for symbol in items:
        np.testing.assert_equal(items[symbol]['scale'],after[symbol]['scale'])
        assert nearest(items[symbol],1000)==nearest(after[symbol],1000)
    changed['SPY'][0]['c']*=2
    with pytest.raises(ValueError,match='vintage'):historical_twins(changed,model)


def test_walk_forward_reports_baselines_and_never_qualifies():
    result=walk_forward(fixture(),max_decisions=60)
    assert len(result['results'])==5
    assert all(r['matching']['observations']==60 and r['fixed']['observations']==60
               and r['paper_qualified'] is False and r['independent_holdout'] is False for r in result['results'].values())


def test_retirement_requires_long_forward_and_protects_niches():
    weak={'key':'SPY:trend:20:80','research_quality':{'score':10,'effective_observations':300,'trades':40,'regime_coverage':3,
           'historical':{'sharpe':-.2,'total_return':-.1},'regimes':[]},
          'forward':{'observations':150,'sharpe':-.4,'return':-.1,'excess_total_return':-.1}}
    assert retirement_candidates([weak])==[weak['key']]
    niche=json.loads(json.dumps(weak));niche['research_quality']['regimes']=[{'metrics':{'sharpe':1,'total_return':.2}}]
    assert retirement_candidates([niche])==[]
    weak['forward']['observations']=10
    assert retirement_candidates([weak])==[]


def test_migration_is_additive_and_backup_restores_history(store,tmp_path):
    store.add_research({'name':'preserved','strategy_key':'SPY:trend:20:80'})
    backup=sqlite3.connect(tmp_path/'backup.db')
    with store.connect() as db:
        db.backup(backup)
        store.init_research_v3(db.cursor())
        store.init_research_v3(db.cursor())
    assert store.recent_research()[0]['name']=='preserved'
    assert backup.execute('SELECT COUNT(*) FROM research_results').fetchone()[0]==1
    backup.close()


def test_calendar_skips_holidays_shortens_early_close_and_has_ten_slots():
    from midas.research_calendar import admit,slot
    from midas.pipeline import schedule
    from zoneinfo import ZoneInfo
    et=ZoneInfo('America/New_York')
    start=datetime(2026,11,2,9,35,tzinfo=et)
    slots={slot(start+timedelta(minutes=i)) for i in range(421)}
    assert len(slots)==10
    now=datetime(2026,11,27,14,tzinfo=et)
    early=[{'date':'2026-11-25','open':'09:30','close':'16:00'},{'date':'2026-11-27','open':'09:30','close':'13:00'}]
    plan,previous=admit(schedule(now),early,now)
    assert not plan['hourly'] and not plan['paper'] and previous=='2026-11-25'
    holiday=datetime(2026,11,26,13,tzinfo=et)
    assert not any(admit(schedule(holiday),early,holiday)[0].values())


def test_research_records_are_deduplicated_losslessly_and_backward_readable(store):
    from midas.storage import _research_json,_decoded
    value={'name':'audit','period':'daily','historical_checks':{'completed_checks':100,'scenarios':{
        'base':{'profitable_checks':25,'checks':[{'start':i,'sharpe':.1,'drawdown':-.2} for i in range(100)]}}}}
    encoded=_research_json(value)
    assert _decoded(encoded)==value
    summary=json.loads(encoded)
    assert summary['period']=='daily'
    assert summary['historical_checks']['completed_checks']==100
    store.add_research(value);store.add_research(value)
    assert len(store.recent_research())==1


def test_exact_evaluation_cache_does_not_recompute_or_borrow_other_data(store):
    from midas.evaluation_cache import evaluate_cached
    calls=[]
    idea={'candidates':[Strategy('trend','trend',20,80)],'training_count':550}
    bars=fixture(1000)['SPY']
    def evaluator(*args):
        calls.append(1);return {'name':'cached','value':len(calls)}
    a=evaluate_cached(store,evaluator,'SPY',bars,idea,'daily',200)
    assert evaluate_cached(store,evaluator,'SPY',bars,idea,'daily',200)==a
    assert len(calls)==1
    changed=json.loads(json.dumps(bars));changed[-1]['c']*=1.001
    assert evaluate_cached(store,evaluator,'SPY',changed,idea,'daily',200)['value']==2


def test_forward_rejects_stale_decisions_and_earns_only_after_full_bar_delay(store):
    from test_pipeline import make_bars
    b=make_bars(500)
    s=Strategy('trend','trend',20,80)
    observation=datetime.fromisoformat(b[-1]['t'])+timedelta(hours=17)
    assert store.observe_shadow('SPY',b,[s],observed_at=observation+timedelta(days=1))['recorded']==0
    assert store.observe_shadow('SPY',b,[s],observed_at=observation)['recorded']==1
    next_bars=make_bars(501)
    assert store.observe_shadow('SPY',next_bars,[s],record_signals=False,observed_at=datetime.fromisoformat(next_bars[-1]['t'])+timedelta(hours=17))['resolved']==0
    two_later=make_bars(502)
    assert store.observe_shadow('SPY',two_later,[s],record_signals=False,observed_at=datetime.fromisoformat(two_later[-1]['t'])+timedelta(hours=17))['resolved']==1
    row=store.shadow_leaders()[0]
    assert row['observations']==1 and row['evidence_policy']=='delayed-v3'


def test_legacy_shadow_results_remain_stored_but_cannot_qualify(store):
    with store.connect() as db:
        db.execute("INSERT INTO strategy_shadows(strategy_key,symbol,bar_time,close_price,signal,created_at,realized_return,benchmark_return) VALUES (?,?,?,?,?,?,?,?)",
                   ('SPY:trend:20:80','SPY','2026-01-02',100,1,'2026-01-03',.1,.01))
    row=store.shadow_leaders()[0]
    assert row['legacy_observations_excluded']==1
    assert row['observations']==0 and row['return'] is None and not row['eligible_shadow']


@pytest.mark.parametrize('mutation',['pre_inception','future','nan','duplicate','naive'])
def test_long_history_cache_validation(mutation):
    from midas.data_catalog import validate_etf_history
    data=fixture(600)['SPY'];cutoff=datetime.fromisoformat(data[-1]['t']).date()
    if mutation=='pre_inception':data[0]['t']='1990-01-01T00:00:00+00:00'
    if mutation=='future':data[-1]['t']=(datetime.fromisoformat(data[-1]['t'])+timedelta(days=1)).isoformat()
    if mutation=='nan':data[-1]['c']=float('nan')
    if mutation=='duplicate':data[-1]['t']=data[-2]['t']
    if mutation=='naive':data[-1]['t']=data[-1]['t'][:19]
    with pytest.raises(ValueError):validate_etf_history('SPY',data,cutoff)


def test_legacy_schema_migration_marks_existing_rows_without_rewriting(tmp_path,monkeypatch):
    path=tmp_path/'old-schema.db'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE strategy_shadows(strategy_key TEXT NOT NULL,symbol TEXT NOT NULL,bar_time TEXT NOT NULL,close_price REAL NOT NULL,signal REAL NOT NULL,realized_return REAL,benchmark_return REAL,created_at TEXT NOT NULL,PRIMARY KEY(strategy_key,bar_time))')
        db.execute("INSERT INTO strategy_shadows VALUES ('SPY:trend:20:80','SPY','2026-01-02',100,1,.1,.01,'2026-01-03')")
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(path))
    migrated=Storage()
    with migrated.connect() as db:
        row=db.execute('SELECT realized_return,evidence_policy FROM strategy_shadows').fetchone()
        assert row==(.1,'legacy')


def test_expired_worker_cannot_overwrite_reclaimed_stress_result(store):
    values=np.random.default_rng(7).normal(0,.01,120)
    store.enqueue_stress('SPY:trend:20:80','lease',values)
    old=store.claim_stress()
    with store.connect() as db:db.execute("UPDATE stress_queue SET started_at='2000-01-01'")
    fresh=store.claim_stress()
    assert fresh['attempt']==old['attempt']+1
    assert not store.finish_stress(old,summary={'wrong_worker':True})
    assert store.finish_stress(fresh,summary={'simulations':10000,'independent_observations_added':0})
    assert not store.finish_stress(old,error='late error')
    assert store.stress_status()['counts']=={'completed':1}


def test_scheduler_recovers_queue_with_only_running_tasks(store,monkeypatch):
    from midas import pipeline,research_calendar
    store.enqueue_stress('SPY:trend:20:80','restart',np.random.default_rng(7).normal(0,.01,120))
    store.claim_stress()
    with store.connect() as db:db.execute("UPDATE stress_queue SET started_at='2000-01-01'")
    monkeypatch.setattr(pipeline,'Storage',lambda:store)
    monkeypatch.setattr(pipeline,'Alpaca',lambda:None)
    monkeypatch.setattr(research_calendar,'market_calendar',lambda *a:[{'date':'2026-11-03','open':'09:30','close':'16:00'}])
    result=pipeline.tick(datetime(2026,11,3,12,tzinfo=timezone.utc))
    assert any(j['job']=='daily_stress_queue' for j in result['jobs'])
    assert store.stress_status()['counts']=={'completed':1}
    assert store.quality_summaries()=={}


def test_interrupted_queue_stops_after_three_attempts(store):
    store.enqueue_stress('SPY:trend:20:80','three',np.random.default_rng(7).normal(0,.01,120))
    for attempt in range(1,4):
        task=store.claim_stress();assert task['attempt']==attempt
        with store.connect() as db:db.execute("UPDATE stress_queue SET started_at='2000-01-01'")
    assert store.claim_stress() is None
    assert store.stress_status()['counts']=={'failed':1}

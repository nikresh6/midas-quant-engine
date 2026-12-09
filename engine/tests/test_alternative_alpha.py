from datetime import datetime,date,timezone
from copy import deepcopy
from midas import alternative_alpha as a

NOW=datetime(2026,12,8,22,tzinfo=timezone.utc)
DAY=date(2026,12,8)

def base(source='SEC Form 4',symbol='XYZ'):
    return {'id':'x','symbol':symbol,'issuer_cik':123,'source':source,'amount':2e6,'event_date':str(DAY),
            'publication_date':str(DAY),'observed_at':NOW.isoformat(),
            'market_context':{'asof':str(DAY),'annualized_volatility_20':.18,'relative_five_session_move':.01},
            'provenance':{'provider':'SEC EDGAR','accession':'a'},'transaction_dates':['2026-12-07'],
            'reporting_owners':[{'owner_cik':'1','officer':True,'officer_title':'CEO'}],
            'fundamentals':{'facts':{k:{'value':v,'filed':'2026-02-01','period_end':'2025-12-31'} for k,v in
              {'revenue':100e6,'net_income':20e6,'operating_cash_flow':25e6}.items()}}}

def contract(amount=2e6,revenue=100e6):
    e=base('USAspending');e.update(amount=amount,amount_kind='positive_transaction_obligation',publication_date=None,
              provenance={'provider':'USAspending','award_id':'award','modification':'1'})
    e['fundamentals']['facts']['revenue']['value']=revenue
    return e

def test_contract_materiality_relative_not_dollars():
    small=a.assessment(contract(revenue=50e6),DAY,NOW)
    large=a.assessment(contract(revenue=50e9),DAY,NOW)
    assert small['materiality_ratio']>large['materiality_ratio']
    assert small['opportunity_score']>large['opportunity_score']
    no_revenue=contract();no_revenue.pop('fundamentals')
    r=a.assessment(no_revenue,DAY,NOW)
    assert not r['qualified'] and 'required_features_missing' in r['blockers']

def test_distinct_owner_clusters_and_no_future_evidence():
    e=base()
    repeat={**e,'id':'repeat'}
    other={**e,'id':'other','reporting_owners':[{'owner_cik':'2','officer':True}],
           'provenance':{'provider':'SEC EDGAR','accession':'b'}}
    future={**other,'id':'future','observed_at':'2026-12-09T00:00:00+00:00','reporting_owners':[{'owner_cik':'3'}]}
    result=a.assessment(e,DAY,NOW,[repeat,other,future])
    assert result['context']['distinct_other_owners']==1
    assert result['context']['supporting_event_ids']==['other']
    assert result['qualified']
    assert a.shadow_eligible('alternative-insider-v2',e,result)
    assert not a.shadow_eligible('alternative-multi-v2',e,result)

def test_cross_source_and_no_unverified_corroboration():
    e=base();c=contract();c['id']='contract'
    fake={**c,'id':'fake','provenance':{}}
    r=a.assessment(e,DAY,NOW,[fake])
    assert not r['context']['corroborating_sources']
    r=a.assessment(e,DAY,NOW,[c])
    assert r['context']['corroborating_sources']==['USAspending']
    assert a.shadow_eligible('alternative-multi-v2',e,r)

def test_confidence_risk_and_future_facts_are_separate():
    e=base();e['market_context']['annualized_volatility_20']=1.0
    r=a.assessment(e,DAY,NOW)
    assert r['risk_score']==100 and not r['qualified']
    e=base();e['market_context'].pop('annualized_volatility_20')
    r=a.assessment(e,DAY,NOW)
    assert r['risk_score'] is None and not r['qualified']
    e=base();e['fundamentals']['facts']['net_income']['filed']='2026-12-09'
    assert 'net_income' not in a.financials(e,DAY)

def test_congress_and_8k_never_eligible():
    e=base('Congressional disclosures');e['disclosure_lag_days']=1
    assert not a.assessment(e,DAY,NOW)['qualified']
    e=base('SEC 8-K');e['items']=['1.03']
    r=a.assessment(e,DAY,NOW)
    assert not r['qualified'] and r['risk_score']>=90

def test_stale_or_revised_never_eligible():
    e=base();e['observed_at']='2026-12-01T00:00:00+00:00'
    assert 'observation_missing_or_stale' in a.assessment(e,DAY,NOW)['blockers']
    e=base();e['revision_detected']=True
    assert 'revision_detected' in a.assessment(e,DAY,NOW)['blockers']


def test_v2_rank_is_independent_of_legacy_score_and_context_truncation():
    strong=base();strong['id']='strong';strong['assessment']={'score':1}
    weak=base();weak['id']='weak';weak['assessment']={'score':100}
    strong['source_assessment']={'opportunity_score':90,'confidence_score':90,'risk_score':20}
    weak['source_assessment']={'opportunity_score':60,'confidence_score':95,'risk_score':10}
    assert [x['id'] for x in a.rank_events([weak,strong])]==['strong','weak']
    older={**strong,'id':'older','observed_at':'2026-11-20T22:00:00+00:00'}
    assert len(a.context_history([strong,strong,older],NOW))==1

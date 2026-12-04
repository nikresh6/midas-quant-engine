from datetime import date
from midas.event_scoring import score_event,revenue_from_facts

def test_missing_factors_explicit():
    event={'source':'USAspending','amount':100000000,'event_date':'2026-12-04'}
    score=score_event(event,date(2026,12,4))
    assert score['coverage']==75
    assert score['decision']!='buy'
    assert [p['key'] for p in score['parts'] if p['value'] is None]==['confirmation','reaction']

def test_independent_evidence_and_revenue():
    event={'source':'USAspending','amount':1000000000,'event_date':'2026-12-04'}
    score=score_event(event,date(2026,12,4),revenue=5000000000,other_sources=['SEC Form 4'],price_change=0.01)
    assert score['coverage']==100 and score['decision']=='buy'
    assert score['score']>=75

def test_future_date_cannot_buy():
    event={'source':'SEC Form 4','amount':1000000,'event_date':'2026-12-05'}
    score=score_event(event,date(2026,12,4),other_sources=['USAspending'],price_change=0)
    assert score['decision']!='buy'

def test_revenue_uses_filed_date():
    sample={'facts':{'us-gaap':{'Revenues':{'units':{'USD':[
        {'start':'2025-01-01','end':'2025-12-31','filed':'2026-02-01','form':'10-K','val':123},
        {'start':'2026-01-01','end':'2026-12-31','filed':'2027-02-01','form':'10-K','val':456}
    ]}}}}}
    assert revenue_from_facts(sample,date(2026,12,4))==123

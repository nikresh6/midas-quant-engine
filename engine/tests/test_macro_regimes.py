"""Retrospective macro tests use fabricated observations, never backtest claims."""
from math import sin
from datetime import date
from midas.macro_regimes import historical_macro_analogues


class Store:
    def __init__(self, rows=None):
        self.rows = rows or {}
    def get_state(self, key):
        return self.rows.get(key)


def synthetic_macro():
    inflation, yields = [], []
    for year in range(1950, 2027):
        for month in range(1, 13):
            if year == 2026 and month > 10:
                break
            stamp = date(year,month,1).isoformat()
            elapsed=(year-1950)*12+month-1
            inflation.append({'date':stamp,
                              'value':100*(1.003 ** elapsed)*(1+0.015*sin(elapsed/17)),
                              'available_at':None,'vintage_verified':False})
            yields.append({'date':stamp,
                           'value':4+2*sin(elapsed/90),
                           'available_at':None,'vintage_verified':False})
    return Store({'macro:v3:CPIAUCSL':{'provider':'FRED','rows':inflation},
                  'macro:v3:GS10':{'provider':'FRED','rows':yields}})


def test_retrospective_analogues_span_decades_without_paper_authorization():
    report=historical_macro_analogues(synthetic_macro())
    assert report['status']=='descriptive_only'
    assert report['span_years'] >= 50
    assert report['causal_eligible'] is False
    assert report['paper_selection_enabled'] is False
    assert report['current']['month']=='2026-10'
    assert len(report['matches'])==5
    timestamps=[int(x['month'][:4])*12+int(x['month'][5:]) for x in report['matches']]
    assert all(abs(x-y)>=12 for i,x in enumerate(timestamps) for y in timestamps[i+1:])
    assert all(int(x['month'][:4])<=2021 for x in report['matches'])
    assert 'revised' in report['warning'].lower()


def test_missing_or_mixed_vintages_never_imply_a_market_signal():
    assert historical_macro_analogues(Store())['status']=='insufficient_data'
    store=synthetic_macro()
    store.rows['macro:v3:GS10']['rows'][-1]['vintage_verified']=True
    report=historical_macro_analogues(store)
    assert report['status']=='insufficient_data'
    assert report['matches']==[]
    assert report['paper_selection_enabled'] is False

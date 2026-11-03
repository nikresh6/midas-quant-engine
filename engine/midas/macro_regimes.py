"""Retrospective 50+ year macro analogue context, never a trading feature.

FRED graph CSV is the latest revised observation vintage. It does NOT show
what a trader knew on each historical decision date. The resulting matches
must not enter the causal ETF matcher, backtest selection, forward journal,
or paper-trading policy.
"""
from datetime import date
from math import isfinite, sqrt


VERSION = 'retrospective-macro-v1'
SOURCES = ('GS10', 'CPIAUCSL')
WARNING = (
    'Retrospective similarity using revised FRED observations, not verified '
    'publication vintages. Not a causal backtest, prediction, or trading signal.'
)


def _monthly(rows):
    result = {}
    for observation in rows:
        stamp = date.fromisoformat(observation['date'])
        value = float(observation['value'])
        if not isfinite(value):
            raise ValueError('Nonfinite macro observation')
        key = stamp.isoformat()[:7]
        # A daily source must use only its latest observation within a month.
        result[key] = (stamp.isoformat(), value)
    return result


def historical_macro_analogues(store, max_matches=5):
    """Compare historically revised inflation and Treasury yield levels.

    Use the two long-running, publicly observable series with broad coverage.
    No point-in-time forecasting claim is possible without dated vintages.
    Fixed percentage-point scales avoid fitting similarity to future returns.
    """
    if type(max_matches) is not int or not 1 <= max_matches <= 10:
        raise ValueError('Invalid match count')
    output = {
        'version':VERSION, 'status':'insufficient_data', 'causal_eligible':False,
        'paper_selection_enabled':False, 'sources':list(SOURCES),
        'warning':WARNING, 'current':None, 'matches':[], 'months_compared':0,
        'first':None, 'last':None, 'span_years':0,
    }
    observed = {}
    for symbol in SOURCES:
        item = store.get_state('macro:v3:' + symbol) or {}
        if item.get('provider') != 'FRED' or not item.get('rows'):
            return output
        if any(row.get('vintage_verified') is True for row in item['rows']):
            # This report explicitly describes a full revised-vintage dataset;
            # mixing vetted vintages would make its provenance misleading.
            return output
        observed[symbol] = _monthly(item['rows'])
    yields = observed['GS10']
    prices = observed['CPIAUCSL']
    episodes = []
    for month in sorted(set(yields) & set(prices)):
        previous = f'{int(month[:4])-1:04d}-{month[5:]}'
        if previous not in prices or prices[previous][1] <= 0:
            continue
        inflation = 100.0 * (prices[month][1] / prices[previous][1] - 1)
        treasury = yields[month][1]
        if isfinite(inflation) and isfinite(treasury):
            episodes.append({'month':month, 'inflation_yoy_pct':round(inflation,3),
                             'treasury_10y_pct':round(treasury,3)})
    if len(episodes) < 120:
        return output
    current = episodes[-1]
    output.update(first=episodes[0]['month'],last=current['month'],
                  months_compared=len(episodes),
                  span_years=round((int(current['month'][:4])*12+int(current['month'][5:])-
                                     int(episodes[0]['month'][:4])*12-int(episodes[0]['month'][5:]))/12,1),
                  current=current)
    present = int(current['month'][:4])*12+int(current['month'][5:])
    candidates = []
    for item in episodes[:-1]:
        time = int(item['month'][:4])*12+int(item['month'][5:])
        if present-time < 60:
            continue  # Distinct older episodes, not adjacent recent months.
        distance = sqrt(((item['inflation_yoy_pct']-current['inflation_yoy_pct'])/3)**2 +
                        ((item['treasury_10y_pct']-current['treasury_10y_pct'])/2)**2)
        candidates.append((distance,time,item))
    selected = []
    for distance, time, item in sorted(candidates,key=lambda x:(x[0],x[1])):
        if all(abs(time-old_time)>=12 for _,old_time,_ in selected):
            selected.append((distance,time,item))
        if len(selected)==max_matches:
            break
    output['matches']=[{**item,'distance':round(distance,3),
                        'similarity_definition':'Euclidean distance with 3pp CPI and 2pp yield scales'}
                       for distance,_,item in selected]
    output['status']='descriptive_only' if selected else 'insufficient_historical_matches'
    return output

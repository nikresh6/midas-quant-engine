"""Fixed risk-managed research challengers and accounting diagnostics.

No broker orders, automatic promotion, sector inference from a catalyst, or
silent corporate-action adjustment. Exposure limits govern new risk only;
market drift may exceed limits and is explicitly reported.
"""
from math import isfinite,sqrt
from statistics import mean,stdev
from datetime import date
from copy import deepcopy

VERSION='portfolio-risk-v1'
ALT='alternative-risk-v1'
ETF='etf-ensemble-risk-v1'
RULES={
 ALT:{'max_position':.05,'max_group':.15,'max_gross':.50,'cash_reserve':.10,'target_vol':.20,
      'max_positions':10,'max_drawdown':.20,'stop_loss':.15,'holding_sessions':20,'min_budget':25.},
 ETF:{'max_position':.20,'max_group':.45,'max_gross':.80,'cash_reserve':.10,'target_vol':.15,
      'max_positions':5,'max_drawdown':.20,'stop_loss':None,'holding_sessions':None,'min_budget':25.},
}
# Fixed, deliberately coarse research grouping, not a current licensed sector
# classification. Unlisted companies share one conservative unknown bucket.
GROUPS={
 'aerospace_defense':'LMT NOC GD RTX BA LHX LDOS HII BAH CACI SAIC KBR BWXT HWM HEI TDG CW AVAV KTOS MRCY DRS',
 'technology':'MSFT AAPL NVDA AMD INTC IBM ORCL PLTR ACN CSCO DELL HPQ HPE AVGO QCOM MU CRM NOW ADBE PANW CRWD FTNT',
 'communication':'GOOGL GOOG META NFLX DIS T VZ',
 'healthcare':'UNH ELV CI HUM CNC MOH CAH COR MCK CVS PFE MRK BMY LLY JNJ GILD AMGN ABT TMO DHR MDT',
 'energy':'XOM CVX COP OXY SLB HAL BKR EOG VLO MPC PSX LNG KMI WMB',
 'industrial':'HON CAT DE GE TXT EMR ETN ROK PH ITW MMM DOV IEX XYL WAB GEV CMI PCAR FDX UPS UNP CSX NSC PWR FLR URI',
 'financial':'JPM BAC WFC C GS MS BLK SCHW V MA',
 'consumer':'AMZN WMT COST TGT HD LOW NKE TSLA F GM SBUX MCD',
}
SECTORS={s:g for g,ss in GROUPS.items() for s in ss.split()}
ETF_GROUPS={'SPY':'equity','QQQ':'equity','IWM':'equity','TLT':'duration','GLD':'gold'}


def number(x):return type(x) in (int,float) and isfinite(x)
def positive(x):return number(x) and x>0


def policy(strategy_id):
    return {'version':VERSION,'strategy_id':strategy_id,**RULES[strategy_id],
            'groups':ETF_GROUPS if strategy_id==ETF else SECTORS,
            'unknown_group':'unknown','group_definition':'Fixed coarse exposure proxy, not verified current sector membership.',
            'sizing':'max position times min(1,target annualized volatility / trailing annualized volatility), then exposure and cash caps',
            'entry':'next verified session open; recheck new risk using opening marks',
            'exit':'next open after close stop or holding-session expiry, or ETF binary cash signal',
            'execution':'research simulation only; 10 bps adverse cost per side'}


def group(strategy_id,symbol):
    return (ETF_GROUPS if strategy_id.startswith('etf-') else SECTORS).get(symbol,'unknown')


def exposure(fund,strategy_id,marks=None):
    """Current mark exposure, optionally at verified next-session opening prices."""
    values={};missing=[]
    for s,p in fund['positions'].items():
        px=(marks.get(s) or {}).get('open') if marks is not None else p.get('mark',p.get('entry'))
        if not positive(px) or (marks is None and p.get('mark_stale')):
            missing.append(s);continue
        values[s]=p['qty']*px
    equity=fund['cash']+sum(values.values())
    groups={}
    for s,v in values.items():
        k=group(strategy_id,s);groups[k]=groups.get(k,0.)+v
    return equity,values,groups,missing


def drawdown(fund):
    # Only the actual running peak from complete marks. No synthetic history.
    rows=[r['equity'] for r in fund.get('history',[]) if r.get('complete') and positive(r.get('equity'))]
    peak=max([fund.get('capital',10000.),fund.get('peak_complete_equity',0.),*rows])
    if not fund.get('valuation_complete') or not positive(fund.get('equity')):return None
    return fund['equity']/peak-1


def budget_room(fund,strategy_id,symbol,marks=None,reserve_pending=True):
    rule=RULES[strategy_id]
    equity,values,groups,missing=exposure(fund,strategy_id,marks)
    if missing or not positive(equity):return 0.,'risk_marks_unavailable'
    pending={s:p['budget'] for s,p in fund['pending'].items() if p['side']=='buy' and s!=symbol} if reserve_pending else {}
    total_pending=sum(pending.values())
    group_pending=sum(v for s,v in pending.items() if group(strategy_id,s)==group(strategy_id,symbol))
    rooms={
        'position_cap':equity*rule['max_position']-values.get(symbol,0.),
        'group_cap':equity*rule['max_group']-groups.get(group(strategy_id,symbol),0.)-group_pending,
        'gross_cap':equity*rule['max_gross']-sum(values.values())-total_pending,
        'cash_reserve':fund['cash']-equity*rule['cash_reserve']-total_pending,
    }
    reason=min(rooms,key=rooms.get)
    return max(0.,rooms[reason]),reason


def plan(fund,symbol,session,reason,context):
    sid=fund['strategy_id'];rule=RULES[sid]
    if symbol in fund['positions']:return 'already_held'
    if symbol in fund['pending']:return 'already_pending'
    if not fund.get('valuation_complete'):return 'incomplete_valuation'
    dd=drawdown(fund)
    if dd is None or dd<=-rule['max_drawdown']:return 'drawdown_pause'
    if len(fund['positions'])+sum(p['side']=='buy' for p in fund['pending'].values())>=rule['max_positions']:return 'position_limit'
    vol=(context or {}).get('annualized_volatility_20')
    if ((context or {}).get('asof')!=session or not positive(vol) or (context or {}).get('sessions',0)<20):
        return 'volatility_unavailable'
    if not (context or {}).get('liquidity_proxy_passed'):return 'liquidity_unverified'
    target=min(fund['capital'],fund['equity'])*rule['max_position']*min(1.,rule['target_vol']/vol)
    room,limiter=budget_room(fund,sid,symbol)
    budget=min(target,room)
    if budget<rule['min_budget']:return limiter if room<rule['min_budget'] else 'below_minimum_budget'
    fund['pending'][symbol]={'side':'buy','session':session,'budget':budget,
        'reason':{**reason,'risk_policy':VERSION,'risk_group':group(sid,symbol),'annualized_volatility_20':vol,
                  'target_budget':target,'approved_budget':budget,'binding_limit':limiter if room<target else 'volatility_size'}}
    return 'buy_planned'


def fill_budget(fund,symbol,intent,marks):
    sid=fund.get('strategy_id')
    if sid not in RULES:return intent['budget'],None
    rule=RULES[sid]
    opening_equity,_,_,missing=exposure(fund,sid,marks)
    if missing or not positive(opening_equity):return 0.,'risk_marks_unavailable'
    peak=max(fund.get('capital',10000.),fund.get('peak_complete_equity',0.),*(r['equity'] for r in fund.get('history',[]) if r.get('complete') and positive(r.get('equity'))))
    if opening_equity/peak-1<=-rule['max_drawdown']:return 0.,'drawdown_pause'
    room,reason=budget_room(fund,sid,symbol,marks,reserve_pending=False)
    # Hold cash against the 10bp cost: gross exposure is at reference open;
    # spend no more than cap, leaving an extra conservative cost buffer.
    budget=min(intent['budget'],room*.999)
    if budget<rule['min_budget']:return 0.,reason
    return budget,None


def exits(fund,session):
    sid=fund['strategy_id'];rule=RULES[sid];rows=[]
    for s,p in fund['positions'].items():
        if p.get('mark_stale'):continue
        reason=None
        if rule['stop_loss'] is not None and p.get('mark',p['entry'])/p['entry']-1<=-rule['stop_loss']:
            reason='close_stop_loss'
        if rule['holding_sessions'] is not None:
            # Count real recorded valuation sessions, not calendar days.
            n=sum(p['entry_session']<=r['session']<=session for r in fund.get('history',[]))
            if n>=rule['holding_sessions'] and reason is None:reason='holding_session_expiry'
        if reason:
            fund['pending'][s]={'side':'sell','session':session,'reason':{'title':reason.replace('_',' '),
                'source':'Risk management','risk_policy':VERSION}}
            rows.append({'symbol':s,'reason':reason})
    return rows


def suspected_discontinuities(fund,marks):
    """Quarantine abrupt raw-price discontinuities, not a split detector."""
    flags={}
    for s,p in fund['positions'].items():
        old=p.get('mark',p.get('entry'));bar=marks.get(s) or {}
        if p.get('price_quarantine'):
            flags[s]=p['price_quarantine'];continue
        if positive(old) and positive(bar.get('open')):
            ratio=bar['open']/old
            if ratio<=.5 or ratio>=1.8:
                flags[s]={'reason':'unverified_raw_price_discontinuity','previous_mark':old,'opening_price':bar['open'],
                          'ratio':ratio,'requires_review':True}
    return flags


def source_of(p):
    reason=p.get('reason') or {}
    return str(reason.get('source') or 'Unclassified')[:100]


def attribution(before,fund,marks,session,fills):
    """Reconcile gross price P&L less explicit adverse costs to equity change."""
    previous=before['equity'];old=before['positions'];new=fund['positions']
    rows={};complete=bool(fund.get('valuation_complete')) and (before.get('valuation_complete',True) is True)
    def add(s,source,gross,cost,realized=None):
        row=rows.setdefault(s,{'symbol':s,'source':source,'gross_price_pnl':0.,'execution_cost':0.,
                               'net_pnl':0.,'realized_trade_pnl':None})
        row['gross_price_pnl']+=gross;row['execution_cost']+=cost;row['net_pnl']+=gross-cost
        if realized is not None:row['realized_trade_pnl']=realized
    trades={t['symbol']:t for t in fills}
    for s in sorted(old.keys()|new.keys()):
        bar=marks.get(s) or {};p=old.get(s);q=new.get(s);t=trades.get(s)
        if not positive(bar.get('open')) or not positive(bar.get('close')):
            complete=False;continue
        if p:
            prior=p.get('mark',p['entry'])
            if p.get('mark_stale') or not positive(prior):complete=False;continue
            if t and t['side']=='sell':
                add(s,source_of(p),p['qty']*(bar['open']-prior),t['adverse_cost'],t['notional']-p['qty']*p['entry'])
            elif q:
                add(s,source_of(p),p['qty']*(bar['close']-prior),0.)
            else:complete=False
        elif q and t and t['side']=='buy':
            add(s,source_of(q),q['qty']*(bar['close']-bar['open']),t['adverse_cost'])
        else:complete=False
    gross=sum(r['gross_price_pnl'] for r in rows.values());cost=sum(r['execution_cost'] for r in rows.values())
    net=gross-cost;change=fund['equity']-previous
    residual=change-net
    if abs(residual)>1e-6*max(1.,abs(previous)):complete=False
    return {'session':session,'status':'reconciled' if complete else 'incomplete','starting_equity':previous,
            'ending_equity':fund['equity'],'equity_change':change if complete else None,
            'gross_price_pnl':gross if complete else None,'execution_cost':cost if complete else None,
            'net_pnl':net if complete else None,'residual':residual if complete else None,
            'positions':list(rows.values()) if complete else [],'method':'Raw price P&L less modeled adverse cost; excludes dividends and corporate actions.'}


def record_attribution(fund,row,gap=False):
    if gap:row={**row,'status':'incomplete','equity_change':None,'gross_price_pnl':None,'execution_cost':None,'net_pnl':None,'residual':None,'positions':[],'reason':'session_gap'}
    summary=fund.setdefault('attribution_totals',{'first_session':row['session'],'reconciled_sessions':0,'incomplete_sessions':0,
                                               'gross_price_pnl':0.,'execution_cost':0.,'net_pnl':0.,'by_source':{}})
    if row['status']=='reconciled':
        summary['reconciled_sessions']+=1
        for k in ('gross_price_pnl','execution_cost','net_pnl'):summary[k]+=row[k]
        for item in row['positions']:
            s=summary['by_source'].setdefault(item['source'],{'gross_price_pnl':0.,'execution_cost':0.,'net_pnl':0.})
            for k in ('gross_price_pnl','execution_cost','net_pnl'):s[k]+=item[k]
    else:summary['incomplete_sessions']+=1
    fund['last_attribution']=row


def diagnostics(fund,benchmark,strategy_id):
    """Actual ledger risk and matched daily-return statistics, not forecasts."""
    equity,values,groups,missing=exposure(fund,strategy_id)
    usable=not missing and positive(equity) and fund.get('valuation_complete')
    out={'policy_version':VERSION,'status':'complete' if usable else 'incomplete','missing_marks':missing,
         'cash_weight':fund['cash']/equity if usable else None,
         'gross_exposure':sum(values.values())/equity if usable else None,
         'position_weights':{s:v/equity for s,v in values.items()} if usable else None,
         'group_weights':{s:v/equity for s,v in groups.items()} if usable else None,
         'group_method':'ETF exposure groups; fixed coarse issuer-sector proxy, unknown bucket for unmapped symbols.',
         'drawdown':drawdown(fund),'risk_limits':RULES.get(strategy_id),'violations':[],
         'latest_attribution':fund.get('last_attribution'),'attribution_totals':fund.get('attribution_totals'),
         'matched_metrics':None,'price_quarantines':{s:p['price_quarantine'] for s,p in fund['positions'].items() if p.get('price_quarantine')}}
    if usable and strategy_id in RULES:
        r=RULES[strategy_id]
        if out['gross_exposure']>r['max_gross']+1e-8:out['violations'].append('gross_drift')
        if out['cash_weight']<r['cash_reserve']-1e-8:out['violations'].append('cash_reserve_drift')
        if any(v>r['max_group']+1e-8 for v in out['group_weights'].values()):out['violations'].append('group_drift')
        if any(v>r['max_position']+1e-8 for v in out['position_weights'].values()):out['violations'].append('position_drift')
        if out['drawdown'] is not None and out['drawdown']<=-r['max_drawdown']:out['violations'].append('drawdown_pause')
    a={r['session']:r for r in fund.get('history',[])};b={r['session']:r for r in benchmark.get('history',[])}
    if not a or not b or not benchmark.get('invested_session'):return out
    # Require a common, contiguous complete window. Never silently drop gaps.
    before=[d for d in b if d<benchmark['invested_session']]
    if not before:return out
    start=max(min(a),max(before))
    dates=sorted(d for d in a.keys()|b.keys() if d>=start)
    if len(dates)<2 or any(d not in a or d not in b or not a[d].get('complete') or not b[d].get('complete')
                           or not positive(a[d].get('equity')) or not positive(b[d].get('equity')) for d in dates):return out
    if any(a[d].get('gap_before') or b[d].get('gap_before') for d in dates[1:]):return out
    r=[a[y]['equity']/a[x]['equity']-1 for x,y in zip(dates,dates[1:])]
    p=[b[y]['equity']/b[x]['equity']-1 for x,y in zip(dates,dates[1:])]
    excess=[x-y for x,y in zip(r,p)]
    total=a[dates[-1]]['equity']/a[dates[0]]['equity']-1
    passive=b[dates[-1]]['equity']/b[dates[0]]['equity']-1
    m={'sessions':len(r),'start':dates[0],'end':dates[-1],'return':total,'benchmark_return':passive,
       'excess_return':total-passive,'sharpe_zero_rf':None,'annualized_volatility':None,'tracking_error':None,
       'information_ratio':None,'beta':None,'annualized_regression_intercept_zero_rf':None,'positive_excess_day_fraction':None}
    if len(r)>=30:
        vol=stdev(r);te=stdev(excess);pv=stdev(p)
        m.update(annualized_volatility=vol*sqrt(252),tracking_error=te*sqrt(252),
                 sharpe_zero_rf=mean(r)/vol*sqrt(252) if vol>1e-12 else None,
                 information_ratio=mean(excess)/te*sqrt(252) if te>1e-12 else None,
                 positive_excess_day_fraction=sum(v>0 for v in excess)/len(excess))
        if pv>1e-12:
            beta=sum((x-mean(r))*(y-mean(p)) for x,y in zip(r,p))/(len(r)-1)/pv**2
            m.update(beta=beta,annualized_regression_intercept_zero_rf=252*(mean(r)-beta*mean(p)))
    out['matched_metrics']=m
    return out

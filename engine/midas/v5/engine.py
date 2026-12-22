"""Adaptive multi-horizon ETF engine (research model ``adaptive-etf-v5``).

One causal pass produces both the walk-forward history and today's decision, so
the thing that is evaluated is exactly the thing that runs.

For every session t the engine
1. builds an equal-risk base portfolio (the null hypothesis: just hold it),
2. computes five deliberately ordinary timing sleeves from closes up to t,
3. describes each asset's regime as four probabilities (trend x turbulence),
4. updates, from outcomes already realised by t, how much money each sleeve
   saved by standing aside in each regime, shrinking asset -> regime -> sleeve
   -> a prior centred on "timing adds nothing",
5. cuts the base weight only as far as trusted sleeves agree on standing aside.

The burden of proof is deliberate. An earlier design (trial T1 in
``research_log.TRIALS``) started from cash and let signals earn exposure; it
lost to its own risk-matched static control on every dataset tried.

The decision at close t fills at the open of t+1. Its first return is the
open(t+1)->open(t+2) return, so evidence for decision t is first usable at t+2.
"""
from hashlib import sha256
from math import sqrt
import json
import numpy as np
from .stats import (performance, probabilistic_sharpe, deflated_sharpe, excess_interval,
                    sessions_needed, sharpe_daily, phi, YEAR)

VERSION = 'adaptive-etf-v5'
UNIVERSE = ('SPY', 'QQQ', 'IWM', 'TLT', 'GLD')
WARMUP = 252
CONFIG = {
    'momentum_horizons': (21, 63, 126, 252),
    'average_fast': 50, 'average_slow': 200,
    'breakout_entry': 55, 'breakout_exit': 20,
    'pullback_window': 5, 'pullback_z': -1.0, 'pullback_max_sessions': 10,
    'relative_window': 126, 'relative_share': .4,
    'volatility_halflife': 20, 'volatility_floor': .04,
    'turbulence_window': 756, 'turbulence_center': .70, 'turbulence_width': .08,
    'regime_smoothing': 5,
    'prior_sharpe': .0, 'prior_sd': .30, 'regime_sd': .30, 'asset_sd': .20,
    'asset_correlation': .50,
    'target_volatility': .10, 'max_weight': .40, 'no_trade_band': .02, 'covariance_window': 126,
    'cost_per_side': .0010,
}
SLEEVES = ('momentum', 'trend_filter', 'breakout', 'pullback', 'relative_strength')
SLEEVE_INFO = {
    'momentum': {'label': 'Momentum', 'horizon': 'Weeks to a year',
                 'plain': 'Has the price risen over the last 1, 3, 6 and 12 months? Each yes adds a quarter position.',
                 'why': 'Time-series momentum: trends have tended to persist for up to about a year across many asset classes.',
                 'source': 'Moskowitz, Ooi and Pedersen (2012)'},
    'trend_filter': {'label': 'Trend filter', 'horizon': 'Months',
                     'plain': 'Half a position when price is above its 200-session average, half when the 50-session average is too.',
                     'why': 'Slow averages have mainly reduced deep drawdowns rather than raised returns.',
                     'source': 'Faber (2007)'},
    'breakout': {'label': 'Breakout', 'horizon': 'Weeks to months',
                 'plain': 'Buy a new 55-session high, hold until price closes below its 20-session low.',
                 'why': 'New highs can mark information being absorbed gradually; the exit is a trailing risk rule.',
                 'source': 'Donchian channels; Hurst, Ooi and Pedersen (2017)'},
    'pullback': {'label': 'Pullback', 'horizon': 'Days',
                 'plain': 'In an uptrend, buy an unusually weak five sessions and leave when price recovers its 5-session average.',
                 'why': 'Short-term reversal is often read as payment for supplying liquidity to sellers.',
                 'source': 'Jegadeesh (1990); Nagel (2012)'},
    'relative_strength': {'label': 'Relative strength', 'horizon': 'Months',
                          'plain': 'Hold only the strongest two of the five ETFs over six months, and only if they rose.',
                          'why': 'Cross-asset leaders have tended to keep leading over intermediate horizons.',
                          'source': 'Asness, Moskowitz and Pedersen (2013)'},
}
REGIMES = ('calm_up', 'turbulent_up', 'calm_down', 'turbulent_down')
REGIME_INFO = {
    'calm_up': {'label': 'Calm uptrend', 'plain': 'Above its long-run average with ordinary price swings.'},
    'turbulent_up': {'label': 'Turbulent uptrend', 'plain': 'Still above its long-run average, but swings are unusually large.'},
    'calm_down': {'label': 'Quiet decline', 'plain': 'Below its long-run average without panic.'},
    'turbulent_down': {'label': 'Stressed decline', 'plain': 'Below its long-run average with unusually large swings.'},
}


def config_id(config=CONFIG):
    return VERSION+'-'+sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:12]


def align(data, universe=None):
    """Common completed sessions only; no fills, no interpolation."""
    symbols = tuple(universe or [s for s in UNIVERSE if s in data])
    maps = {}
    for s in symbols:
        rows = data[s]
        m = {r['t'][:10]: r for r in rows}
        if len(m) != len(rows):
            raise ValueError('Duplicate sessions for '+s)
        maps[s] = m
    dates = sorted(set.intersection(*(set(m) for m in maps.values())))
    if len(dates) < WARMUP+60:
        raise ValueError('At least 312 common completed sessions are required')
    def column(k):
        return np.array([[float(maps[s][d][k]) for d in dates] for s in symbols])
    close, opening = column('c'), column('o')
    high = column('h') if all('h' in maps[s][dates[0]] for s in symbols) else np.maximum(close, opening)
    low = column('l') if all('l' in maps[s][dates[0]] for s in symbols) else np.minimum(close, opening)
    for x in (close, opening, high, low):
        if not np.isfinite(x).all() or (x <= 0).any():
            raise ValueError('Invalid prices')
    return symbols, dates, {'open': opening, 'high': high, 'low': low, 'close': close}


def rolling_mean(x, n):
    out = np.full(x.shape, np.nan)
    c = np.cumsum(np.concatenate([np.zeros((x.shape[0], 1)), x], axis=1), axis=1)
    out[:, n-1:] = (c[:, n:]-c[:, :-n])/n
    return out


def rolling_extreme(x, n, op):
    """Extreme of the n sessions strictly before each session."""
    out = np.full(x.shape, np.nan)
    windows = np.lib.stride_tricks.sliding_window_view(x, n, axis=1)
    out[:, n:] = op(windows[:, :-1], axis=2)
    return out


def ewma_volatility(close, halflife, floor):
    r = np.diff(np.log(close), axis=1)
    lam = .5**(1/halflife)
    out = np.full(close.shape, np.nan)
    v = r[:, :20].var(axis=1)
    out[:, 20] = v
    for t in range(20, r.shape[1]):
        v = lam*v+(1-lam)*r[:, t]**2
        out[:, t+1] = v
    return np.maximum(np.sqrt(out*YEAR), floor)


def indicators(px, config=CONFIG):
    c = px['close']
    n = config['pullback_window']
    log_change = np.full(c.shape, np.nan)
    log_change[:, n:] = np.log(c[:, n:]/c[:, :-n])
    vol = ewma_volatility(c, config['volatility_halflife'], config['volatility_floor'])
    return {'sma_fast': rolling_mean(c, config['average_fast']), 'sma_slow': rolling_mean(c, config['average_slow']),
            'sma_pullback': rolling_mean(c, n), 'channel_high': rolling_extreme(c, config['breakout_entry'], np.max),
            'channel_low': rolling_extreme(c, config['breakout_exit'], np.min), 'volatility': vol,
            'pullback_z': log_change/(vol*sqrt(n/YEAR))}


def sleeve_positions(px, ind, config=CONFIG):
    """[sleeve, asset, session] targets in [0, 1], known at that session's close."""
    c = px['close']
    assets, T = c.shape
    out = np.zeros((len(SLEEVES), assets, T))
    momentum = np.zeros(c.shape)
    for h in config['momentum_horizons']:
        momentum[:, h:] += (c[:, h:] > c[:, :-h])/len(config['momentum_horizons'])
    out[0] = momentum
    with np.errstate(invalid='ignore'):
        out[1] = .5*(c > ind['sma_slow'])+.5*(ind['sma_fast'] > ind['sma_slow'])
        up = c > ind['sma_slow']
    for a in range(assets):
        inside = False
        held = 0
        for t in range(WARMUP, T):
            if inside and c[a, t] < ind['channel_low'][a, t]:
                inside = False
            elif not inside and c[a, t] > ind['channel_high'][a, t]:
                inside = True
            out[2, a, t] = inside
            if held:
                held = 0 if c[a, t] > ind['sma_pullback'][a, t] or held >= config['pullback_max_sessions'] else held+1
            elif up[a, t] and ind['pullback_z'][a, t] < config['pullback_z']:
                held = 1
            out[3, a, t] = held > 0
    w = config['relative_window']
    change = np.full(c.shape, -np.inf)
    change[:, w:] = c[:, w:]/c[:, :-w]-1
    keep = max(1, round(config['relative_share']*assets))
    rank = np.argsort(np.argsort(-change, axis=0, kind='stable'), axis=0, kind='stable')
    out[4] = (rank < keep) & (change > 0)
    out[:, :, :WARMUP] = 0.
    return out


def regime_probabilities(px, ind, config=CONFIG):
    """[regime, asset, session] probabilities. Transparent rules, not a hidden state."""
    c = px['close']
    assets, T = c.shape
    vol = ind['volatility']
    with np.errstate(invalid='ignore', divide='ignore'):
        distance = np.log(c/ind['sma_slow'])/(vol*sqrt(config['average_slow']/3/YEAR))
    up = np.full(c.shape, .5)
    turbulent = np.full(c.shape, .5)
    alpha = 1-.5**(1/config['regime_smoothing'])
    for a in range(assets):
        prior_up = prior_turbulent = None
        for t in range(WARMUP, T):
            window = vol[a, max(20, t-config['turbulence_window']):t+1]
            share = float((window <= vol[a, t]).mean())
            raw_up = phi(2*distance[a, t])
            raw_turbulent = 1/(1+np.exp(-(share-config['turbulence_center'])/config['turbulence_width']))
            prior_up = raw_up if prior_up is None else prior_up+alpha*(raw_up-prior_up)
            prior_turbulent = raw_turbulent if prior_turbulent is None else prior_turbulent+alpha*(raw_turbulent-prior_turbulent)
            up[a, t], turbulent[a, t] = prior_up, prior_turbulent
    return np.stack([up*(1-turbulent), up*turbulent, (1-up)*(1-turbulent), (1-up)*turbulent])


def posterior(total, exposure, config=CONFIG):
    """Normal shrinkage of the daily Sharpe saved per unit of standing aside.

    `total`/`exposure` are [sleeve, regime, asset] sums of (sleeve minus hold)
    vol-scaled net return, and of days spent out of the market. Unit observation variance is the vol scaling itself.
    Correlated assets are discounted before pooling.
    """
    assets = total.shape[2]
    root = sqrt(YEAR)
    m0, v0 = config['prior_sharpe']/root, (config['prior_sd']/root)**2
    vr, va = (config['regime_sd']/root)**2, (config['asset_sd']/root)**2
    discount = 1+(assets-1)*config['asset_correlation']
    def update(mean, variance, s, n):
        precision = 1/variance+n
        return (mean/variance+s)/precision, 1/precision
    ms, vs = update(m0, v0, total.sum(axis=(1, 2))/discount, exposure.sum(axis=(1, 2))/discount)
    mr, vv = update(ms[:, None], vs[:, None]+vr, total.sum(axis=2)/discount, exposure.sum(axis=2)/discount)
    ma, vaa = update(mr[:, :, None], vv[:, :, None]+va, total, exposure)
    return {'sleeve': (ms, vs), 'regime': (mr, vv), 'asset': (ma, vaa)}


def base_weights(vol, returns, config=CONFIG):
    """Equal-risk weights scaled to the volatility target; never levered."""
    w = 1/vol
    w = w/w.sum()
    w = np.minimum(w, config['max_weight'])
    correlation = np.corrcoef(returns) if returns.shape[1] > 20 else np.eye(len(vol))
    correlation = np.nan_to_num(correlation)
    correlation = .7*correlation+.3*np.eye(len(vol))
    covariance = correlation*np.outer(vol, vol)
    expected = sqrt(float(w@covariance@w))
    return w*min(1., config['target_volatility']/expected), covariance


def run(data, config=CONFIG, universe=None, learn=True):
    """Full causal pass. Returns arrays plus the final decision's working."""
    symbols, dates, px = align(data, universe)
    c, o = px['close'], px['open']
    assets, T = c.shape
    ind = indicators(px, config)
    pos = sleeve_positions(px, ind, config)
    prob = regime_probabilities(px, ind, config)
    vol = ind['volatility']
    returns = np.zeros(c.shape)
    returns[:, 1:] = c[:, 1:]/c[:, :-1]-1
    total = np.zeros((len(SLEEVES), len(REGIMES), assets))
    exposure = np.zeros_like(total)
    cost = config['cost_per_side']
    target = np.zeros((assets, T))
    conviction = np.zeros((assets, T))
    static = np.zeros((assets, T))
    trust_path = np.zeros((len(SLEEVES), T))
    post = None
    for t in range(WARMUP, T):
        u = t-2
        if u >= WARMUP:
            earned = o[:, u+2]/o[:, u+1]-1
            aside = 1-pos[:, :, u]
            turnover = np.abs(pos[:, :, u]-(pos[:, :, u-1] if u > WARMUP else 1.))
            unit = vol[:, u]/sqrt(YEAR)
            saved = (-aside*earned-turnover*cost)/unit
            total += saved[:, None, :]*prob[None, :, :, u]
            exposure += aside[:, None, :]*prob[None, :, :, u]
        post = posterior(total if learn else total*0, exposure if learn else exposure*0, config)
        mean, variance = post['asset']
        p = prob[:, :, t]
        edge = (mean*p[None]).sum(axis=1)
        spread = np.sqrt((variance*p[None]).sum(axis=1))
        trust = np.maximum(0., 2*np.vectorize(phi)(edge/spread)-1)
        weight = trust.sum(axis=0)
        agreement = np.where(weight > 1e-9, (trust*(1-pos[:, :, t])).sum(axis=0)/np.maximum(weight, 1e-9), 0.)
        confidence = np.where(weight > 1e-9, (trust**2).sum(axis=0)/np.maximum(weight, 1e-9), 0.)
        conviction[:, t] = 1-agreement*confidence
        base, covariance = base_weights(vol[:, t], returns[:, max(1, t-config['covariance_window']+1):t+1], config)
        target[:, t] = base*conviction[:, t]
        static[:, t] = base
        trust_path[:, t] = trust.mean(axis=1)
    detail = {'edge': edge*sqrt(YEAR), 'spread': spread*sqrt(YEAR), 'trust': trust, 'agreement': agreement,
              'confidence': confidence, 'base': base, 'covariance': covariance, 'posterior': post,
              'exposure': exposure}
    return {'symbols': symbols, 'dates': dates, 'prices': px, 'indicators': ind, 'positions': pos,
            'regimes': prob, 'target': target, 'static': static, 'conviction': conviction,
            'trust_path': trust_path, 'detail': detail, 'config': config}


def simulate(open_, close, target, start, cost, band):
    """Dollar-exact portfolio path: decide at close t, trade at open t+1.

    Returns daily close-to-close net returns indexed from start+1, turnover and
    the realised post-trade weights. Prices are total-return adjusted.
    """
    assets, T = close.shape
    value = np.zeros(assets)
    cash = 1.
    out, turns, held = [], [], []
    for t in range(start+1, T):
        before = cash+value.sum()
        value = value*open_[:, t]/close[:, t-1]
        equity = cash+value.sum()
        want = target[:, t-1]
        current = value/equity
        move = np.where((np.abs(want-current) >= band) | ((want <= 1e-9) & (current > 0)), want-current, 0.)
        trade = move*equity
        fee = np.abs(trade).sum()*cost
        if trade.sum()+fee > cash:
            buys = np.maximum(trade, 0).sum()
            sells = -np.minimum(trade, 0).sum()
            room = max(0., (cash+sells*(1-cost))/(buys*(1+cost))) if buys else 0.
            trade = np.where(trade > 0, trade*min(1., room), trade)
            fee = np.abs(trade).sum()*cost
        value = value+trade
        cash = cash-trade.sum()-fee
        turns.append(np.abs(trade).sum()/equity)
        value = value*close[:, t]/open_[:, t]
        after = cash+value.sum()
        out.append(after/before-1)
        held.append(value/after)
    return np.array(out), np.array(turns), np.array(held).T


def passive(open_, close, start, cost):
    """Equal-weight buy once at the first tradable open, then never trade."""
    assets, T = close.shape
    value = np.full(assets, 1/assets/(1+cost))
    out = []
    previous = 1.
    for t in range(start+1, T):
        value = value*(close[:, t]/(open_[:, t] if t == start+1 else close[:, t-1]))
        now = value.sum()
        out.append(now/previous-1)
        previous = now
    return np.array(out)


def evaluate(result, trials=1, draws=600, start=None):
    """Walk-forward report. Historical simulation, never forward evidence."""
    cfg = result['config']
    px = result['prices']
    start = WARMUP+252 if start is None else start
    cost, band = cfg['cost_per_side'], cfg['no_trade_band']
    net, turnover, held = simulate(px['open'], px['close'], result['target'], start, cost, band)
    control, control_turnover, _ = simulate(px['open'], px['close'], result['static'], start, cost, band)
    buy_hold = passive(px['open'], px['close'], start, cost)
    gross, _, _ = simulate(px['open'], px['close'], result['target'], start, 0., band)
    dates = result['dates'][start+1:]
    scale = net.std()/control.std() if control.std() > 0 else 1.
    report = {'kind': 'historical_simulation', 'model_id': config_id(cfg), 'start': dates[0], 'end': dates[-1],
              'strategy': performance(net), 'static_control': performance(control), 'buy_hold': performance(buy_hold),
              'annual_turnover': float(turnover.mean()*YEAR), 'static_annual_turnover': float(control_turnover.mean()*YEAR),
              'average_invested': float(held.sum(axis=0).mean()),
              'probabilistic_sharpe': probabilistic_sharpe(net), 'deflated_sharpe': deflated_sharpe(net, trials),
              'versus_risk_matched_static': excess_interval(net, control*scale, draws),
              'versus_buy_hold': excess_interval(net, buy_hold, draws),
              'cost_drag_annual': float((gross.mean()-net.mean())*YEAR),
              'sessions_to_detect': sessions_needed(performance(net)['sharpe'])}
    curve = lambda r: np.cumprod(1+r)
    step = max(1, len(net)//260)
    picks = list(range(0, len(net), step))
    if picks[-1] != len(net)-1:
        picks.append(len(net)-1)
    a, b, d = curve(net), curve(control), curve(buy_hold)
    report['curve'] = [{'date': dates[i], 'strategy': float(a[i]), 'static': float(b[i]), 'buy_hold': float(d[i])} for i in picks]
    years = {}
    for i, day in enumerate(dates):
        years.setdefault(day[:4], []).append(i)
    report['years'] = [{'year': y, 'strategy': float(np.prod(1+net[ix])-1), 'static': float(np.prod(1+control[ix])-1),
                        'buy_hold': float(np.prod(1+buy_hold[ix])-1), 'sessions': len(ix)} for y, ix in years.items()]
    return report, {'net': net, 'control': control, 'buy_hold': buy_hold, 'dates': dates}


def sleeve_table(result):
    """Descriptive walk-forward results by sleeve, asset and dominant regime."""
    px, pos, prob = result['prices'], result['positions'], result['regimes']
    cost = result['config']['cost_per_side']
    o = px['open']
    T = o.shape[1]
    earned = o[:, WARMUP+2:]/o[:, WARMUP+1:-1]-1
    stop = T-2
    p = pos[:, :, WARMUP:stop]
    turnover = np.abs(np.diff(np.concatenate([np.zeros((*p.shape[:2], 1)), p], axis=2), axis=2))
    net = p*earned-turnover*cost
    state = prob[:, :, WARMUP:stop].argmax(axis=0)
    rows = []
    for k, sleeve in enumerate(SLEEVES):
        for a, symbol in enumerate(result['symbols']):
            r = net[k, a]
            full = performance(r)
            row = {'sleeve': sleeve, 'symbol': symbol, 'sharpe': full['sharpe'], 'annual_return': full['annual_return'],
                   'max_drawdown': full['max_drawdown'], 'exposure': float(p[k, a].mean()),
                   'trades_per_year': float(turnover[k, a].sum()/2/len(r)*YEAR), 'regimes': {}}
            for g, name in enumerate(REGIMES):
                m = (state[a] == g)
                active = m & (p[k, a] > 0)
                s = sharpe_daily(r[m]) if m.sum() > 40 else None
                row['regimes'][name] = {'sessions': int(m.sum()), 'active': int(active.sum()),
                                        'sharpe': s*sqrt(YEAR) if s is not None else None,
                                        'standard_error': float(sqrt(YEAR/m.sum())) if m.sum() else None}
            rows.append(row)
    return rows


def transitions(result, horizon=21):
    """How often each regime led to each other regime one month later."""
    state = result['regimes'][:, :, WARMUP:].argmax(axis=0)
    out = {}
    for a, symbol in enumerate(result['symbols']):
        s = state[a]
        matrix = np.zeros((4, 4))
        for i, j in zip(s[:-horizon], s[horizon:]):
            matrix[i, j] += 1
        runs = 1+int((np.diff(s) != 0).sum())
        out[symbol] = {'horizon': horizon, 'spells': runs, 'average_spell_sessions': len(s)/runs,
                       'rows': {REGIMES[i]: {'sessions': int(matrix[i].sum()),
                                'to': {REGIMES[j]: (float(matrix[i, j]/matrix[i].sum()) if matrix[i].sum() else None)
                                       for j in range(4)}} for i in range(4)}}
    return out


def analogue_features(result):
    c, ind = result['prices']['close'], result['indicators']
    assets, T = c.shape
    f = np.full((5, assets, T), np.nan)
    f[0, :, 21:] = c[:, 21:]/c[:, :-21]-1
    f[1, :, 63:] = c[:, 63:]/c[:, :-63]-1
    f[2] = c/ind['sma_slow']-1
    f[3] = ind['volatility']
    windows = np.lib.stride_tricks.sliding_window_view(c, 252, axis=1).max(axis=2)
    f[4, :, 251:] = c[:, 251:]/windows-1
    return f


ANALOGUE_FEATURES = ('1-month return', '3-month return', 'Distance from 200-session average', 'Volatility', 'Drawdown from 1-year high')


def analogues(result, symbol, count=10, horizon=21, separation=63):
    """Nearest past states AND an out-of-sample test of whether nearness predicts."""
    a = result['symbols'].index(symbol)
    f = analogue_features(result)[:, a]
    c = result['prices']['close'][a]
    T = len(c)
    first = WARMUP
    def nearest(t):
        end = t-horizon
        if end-first < 252:
            return []
        bank = f[:, first:end]
        scale = np.maximum(bank.std(axis=1), 1e-6)
        distance = np.sqrt((((bank-f[:, t][:, None])/scale[:, None])**2).mean(axis=0))
        picks = []
        for i in np.argsort(distance, kind='stable'):
            if all(abs(int(i)-j) >= separation for j, _ in picks):
                picks.append((int(i), float(distance[i])))
            if len(picks) == count:
                break
        return [(i+first, d) for i, d in picks]
    forward = np.full(T, np.nan)
    forward[:-horizon] = c[horizon:]/c[:-horizon]-1
    guess, plain, actual = [], [], []
    for t in range(first+600, T-horizon, horizon):
        picks = nearest(t)
        if len(picks) < count//2:
            continue
        guess.append(np.mean([forward[i] for i, _ in picks]))
        plain.append(np.mean(forward[first:t-horizon]))
        actual.append(forward[t])
    skill = None
    if len(actual) >= 12:
        g, p, y = map(np.array, (guess, plain, actual))
        base = ((y-p)**2).sum()
        skill = {'tests': len(y), 'r_squared': float(1-((y-g)**2).sum()/base) if base > 0 else None,
                 'direction_hit_rate': float((np.sign(g) == np.sign(y)).mean()),
                 'always_up_hit_rate': float((y > 0).mean())}
    today = nearest(T-1)
    paths = []
    for i, d in today:
        paths.append({'date': result['dates'][i], 'distance': d, 'forward_return': float(forward[i]),
                      'path': [float(c[i+j]/c[i]-1) for j in range(0, horizon+1, 3)],
                      'before': [float(c[i-j]/c[i]-1) for j in range(63, 0, -7)]})
    outcomes = [x['forward_return'] for x in paths]
    return {'symbol': symbol, 'horizon': horizon, 'features': dict(zip(ANALOGUE_FEATURES, map(float, f[:, -1]))),
            'matches': paths, 'skill': skill,
            'current_path': [float(c[-1-j]/c[-1]-1) for j in range(63, 0, -7)],
            'summary': None if not outcomes else {'median': float(np.median(outcomes)), 'worst': float(min(outcomes)),
                                                 'best': float(max(outcomes)), 'positive': int(sum(x > 0 for x in outcomes)), 'count': len(outcomes)}}


def conditions(result, symbol):
    """The exact numbers each sleeve compared at the latest close."""
    a = result['symbols'].index(symbol)
    cfg, ind, c = result['config'], result['indicators'], result['prices']['close'][a]
    now = float(c[-1])
    def row(label, left, op, right):
        return {'condition': label, 'left': float(left), 'operator': op, 'right': float(right),
                'passed': bool(left > right if op == '>' else left < right)}
    at = lambda k: float(ind[k][a, -1])
    w = cfg['relative_window']
    change = result['prices']['close'][:, -1]/result['prices']['close'][:, -1-w]-1
    keep = max(1, round(cfg['relative_share']*len(change)))
    order = np.argsort(-change, kind='stable')
    rank = int(np.where(order == a)[0][0])+1
    inside = bool(result['positions'][2, a, -2])
    return {
        'momentum': [row(f'Close above close {h} sessions ago', now, '>', c[-1-h]) for h in cfg['momentum_horizons']],
        'trend_filter': [row('Close above 200-session average', now, '>', at('sma_slow')),
                         row('50-session average above 200-session average', at('sma_fast'), '>', at('sma_slow'))],
        'breakout': [row('Holding: close stays above the 20-session low', now, '>', at('channel_low')) if inside
                     else row('Close above the prior 55-session high', now, '>', at('channel_high'))],
        'pullback': [row('Close above 200-session average', now, '>', at('sma_slow')),
                     row('Five-session move, in standard deviations, below -1', at('pullback_z'), '<', cfg['pullback_z'])],
        'relative_strength': [row('Six-month rank within the top two', rank, '<', keep+.5),
                              row('Six-month return above zero', change[a], '>', 0.)],
    }


def explain(result):
    """Latest decision with every number needed to reproduce the target weight."""
    d, cfg = result['detail'], result['config']
    out = []
    for a, symbol in enumerate(result['symbols']):
        p = result['regimes'][:, a, -1]
        g = int(p.argmax())
        checks = conditions(result, symbol)
        sleeves = []
        for k, sleeve in enumerate(SLEEVES):
            sleeves.append({'sleeve': sleeve, 'position': float(result['positions'][k, a, -1]),
                            'trust': float(d['trust'][k, a]), 'expected_sharpe': float(d['edge'][k, a]),
                            'uncertainty': float(d['spread'][k, a]),
                            'evidence_sessions': float((d['exposure'][k, :, a]*p).sum()/max(1e-9, (p**2).sum())),
                            'conditions': checks[sleeve]})
        out.append({'symbol': symbol, 'close': float(result['prices']['close'][a, -1]),
                    'regime': REGIMES[g], 'regime_probabilities': {r: float(p[i]) for i, r in enumerate(REGIMES)},
                    'volatility': float(result['indicators']['volatility'][a, -1]),
                    'base_weight': float(d['base'][a]), 'agreement': float(d['agreement'][a]),
                    'confidence': float(d['confidence'][a]), 'conviction': float(result['conviction'][a, -1]),
                    'target_weight': float(result['target'][a, -1]), 'sleeves': sleeves})
    w = result['target'][:, -1]
    return {'model_id': config_id(cfg), 'version': VERSION, 'session': result['dates'][-1], 'assets': out,
            'invested': float(w.sum()), 'cash': float(1-w.sum()),
            'expected_volatility': float(sqrt(max(0., w@d['covariance']@w))),
            'formula': 'target = equal-risk base weight x (1 - share of trusted sleeves standing aside x confidence in them)'}

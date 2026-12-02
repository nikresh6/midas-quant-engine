"""Point-in-time research starter. Does not invent discovered online strategies."""
from datetime import date
from types import MappingProxyType
from .core import Strategy, training_result, split_backtest, bootstrap_stress

STRATEGY_IDEAS = [
    ('trend','Slow/fast moving average crossover',[(10,60),(20,80),(40,120)]),
    ('reversion','Mean reversion following pullbacks',[(3,25),(5,30),(8,40)]),
    ('breakout','Price breakout with trend filter',[(10,60),(20,90),(40,120)]),
    ('momentum','Dual-horizon absolute momentum',[(20,90),(40,120),(60,200)]),
    ('volatility','Volatility-filtered breakout',[(10,60),(20,90),(30,120)]),
]

# The 5:30 AM ChatGPT strategy-development task may add a date-keyed idea here
# after implementation/review. Do not modify earlier dates or rewrite scored history.
# Each entry is (family, human-readable hypothesis, [(fast,slow), ...]).
DAILY_IDEA_OVERRIDES = MappingProxyType({
    '2026-12-02': (
        'occupation_reclaim',
        'Reclaiming a reference price after prolonged underwater occupation predicts recovery continuation',
        ((80, 126),),
    ),
    '2026-12-01': (
        'feedback_asymmetry',
        'Positive return-volatility time-direction asymmetry predicts more favorable exposure',
        ((15, 126),),
    ),
    '2026-11-30': (
        'record_pressure',
        'An excess of strict upward price records over downward records predicts continuation',
        ((10, 126),),
    ),
    '2026-11-29': (
        'bounce_relief',
        'Falling return-based bid-ask-bounce proxy predicts subsequent liquidity relief',
        ((21, 126),),
    ),
    '2026-11-28': (
        'permutation_order',
        'Low four-return permutation entropy identifies ordered positive drift worth following',
        ((90, 126),),
    ),
    '2026-11-24': (
        'tail_compensation',
        'Heavy downside-tail shape predicts compensation for rare-loss risk',
        ((10, 126),),
    ),
    '2026-11-23': (
        'passage_speed',
        'Faster completed gain passage than loss passage predicts positive subsequent returns',
        ((2, 126),),
    ),
    '2026-11-22': (
        'median_block',
        'Positive median of disjoint block mean log returns predicts robust drift',
        ((9, 126),),
    ),
    # Supersedes duplicate fip_continuity registration from commit 428bb98.
    # Its report and provenance remain as rejected audit evidence; PR 11 predates it.
    '2026-11-21': (
        'bipower_gap',
        'Positive drift with low adjacent-absolute-return variation deficit predicts continuation',
        ((20, 126),),
    ),
    '2026-11-20': (
        'vol_stability',
        'Stable rolling realized volatility predicts more favorable subsequent exposure',
        ((21, 126),),
    ),
    '2026-11-19': (
        'lskew_premium',
        'Negative return L-skewness predicts compensation for asymmetric risk',
        ((10, 126),),
    ),
    '2026-11-18': (
        'wealth_consensus',
        'Wealth-weighted fixed ETF/cash experts produce a risk-on allocation consensus',
        ((11, 126),),
    ),
    '2026-11-17': (
        'news_relief',
        'Asymmetric shock-to-risk forecasts identify lower-risk exposure during positive drift',
        ((21, 126),),
    ),
    '2026-11-16': (
        'threshold_response',
        'Separate lag-return responses after losses and gains forecast cost-covering next returns',
        ((21, 126),),
    ),
    '2026-11-15': (
        'latent_trend',
        'A filtered latent slope above cost and model uncertainty predicts sustained gains',
        ((21, 126),),
    ),
    '2026-11-14': (
        'rank_shift',
        'Broad improvement in the rank distribution of recent returns predicts continuation',
        ((21, 126),),
    ),
    '2026-11-13': (
        'variance_compensation',
        'A positive lagged variance-return relation forecasts compensation for risk',
        ((21, 126),),
    ),
    '2026-11-12': (
        'spell_hazard',
        'Observed negative-spell duration predicts a cost-covering reversal',
        ((8, 126),),
    ),
    '2026-11-11': (
        'prospect_discount',
        'Low cumulative prospect value of completed return blocks predicts a behavioral discount',
        ((5, 125),),
    ),
    '2026-10-16': (
        'variance_ratio',
        'Positive drift with statistically detectable return persistence',
        ((2, 126), (4, 126), (8, 126)),
    ),
    '2026-11-02': (
        'efficiency_ratio',
        'Kaufman signed directional efficiency above a fixed threshold, confirmed by long mean',
        ((10, 60), (20, 90), (30, 120)),
    ),
    '2026-11-05': (
        'ordinal_lift',
        'Three-return order predicts a higher up-bar rate than the unconditional window',
        ((12, 126),),
    ),
    '2026-11-06': (
        'extrema_recency',
        'Fresh closing high and an older closing low predict sustained upward movement',
        ((5, 25),),
    ),
    '2026-11-07': (
        'harmonic_phase',
        'A stable fixed-period price cycle forecasts positive next-bar movement',
        ((20, 120),),
    ),
    '2026-11-08': (
        'max_cooling',
        'Lower recent positive-return maxima than the preceding historical norm predict better returns',
        ((21, 126),),
    ),
    '2026-11-09': (
        'ou_recovery',
        'A lagged mean-reversion fit predicts cost-covering recovery below local equilibrium',
        ((21, 126),),
    ),
    '2026-11-10': (
        'bayes_shift',
        'Posterior support for a recent positive drift regime predicts continuation after costs',
        ((21, 126),),
    ),
})

def daily_idea(on_date:date):
    """Deterministic offline starter idea rotation, not AI or online research."""
    family, title, params = DAILY_IDEA_OVERRIDES.get(
        on_date.isoformat(), STRATEGY_IDEAS[on_date.toordinal() % len(STRATEGY_IDEAS)])
    return {'family':family, 'title':title, 'candidates':[
         Strategy(f'{family} · {fast}/{slow}',family,fast,slow) for fast,slow in params]}

def latest_dated_idea(on_date: date):
    """Newest dated, code-reviewed hypothesis, including past days at noon.

    This ensures today's experimental strategy is not silently lost when the
    ordinary daily idea rotates. Never import an unreviewed remote strategy.
    """
    eligible = [key for key in DAILY_IDEA_OVERRIDES if key <= on_date.isoformat()]
    return daily_idea(date.fromisoformat(max(eligible))) if eligible else daily_idea(on_date)



def diversified_idea(on_date: date):
    """Bounded cross-family discovery chosen entirely before seeing returns.

    Keep the newest reviewed hypothesis, today's rotation, and independent
    predeclared fallback ideas. Nine parameter candidates at most; this is
    research diversity, not a claim that one family has an edge.
    Noon still evaluates the newest dated idea alone for an apples-to-apples
    daily record.
    """
    latest = latest_dated_idea(on_date)
    rotating = daily_idea(on_date)
    pool = list(latest["candidates"])
    pool.extend(rotating["candidates"])
    # Always compare a trend and a pullback baseline, selected without any
    # knowledge of the market prices or holdout outcomes.
    for family in ("trend", "reversion"):
        _, _, params = next(item for item in STRATEGY_IDEAS if item[0] == family)
        pool.extend(Strategy(f'{family} · {fast}/{slow}',family,fast,slow)
                    for fast,slow in params)
    # Deduplication prevents repeated attempts from accidentally giving a
    # family more weight. Hard ceiling protects free Render compute.
    unique={}
    for candidate in pool:
        unique.setdefault((candidate.family,candidate.fast,candidate.slow), candidate)
    candidates=list(unique.values())
    return {"family":"diversified", "title":"Registered hypothesis versus predeclared trend/reversion controls",
            "candidates":candidates[:12], "families":list(dict.fromkeys(x.family for x in candidates[:12]))}

def evaluate_daily_idea(prices, day=None, n_simulations=10_000):
    """Choose by train performance, then score untouched holdout once."""
    idea = daily_idea(day or date.today())
    shortlist=[]
    for s in idea['candidates']:
        train = training_result(s,prices)
        score = train['sharpe'] - max(0,-train['max_drawdown']-.10)*5
        shortlist.append((score,s))
    _, winner = max(shortlist,key=lambda x:x[0])
    result = split_backtest(winner,prices)
    # Holdout evaluated once after selection. One filtered point estimate can still be noisy.
    stress = bootstrap_stress(result['test_returns'],n=n_simulations)
    return {'date':str(day or date.today()), 'name':winner.name,
            'family':winner.family,'origin':('dated research hypothesis' if str(day or date.today()) in DAILY_IDEA_OVERRIDES else 'seeded research template'),
            'status':'RESEARCH_ONLY', 'train':result['train'],
            'out_of_sample':result['test'],'robustness':stress,
            'notes':'Not authorized for paper/live promotion. Needs multiple walk-forward windows, market regimes and shadow observation.'}


def all_candidates():
    """Stable, code-reviewed candidate pool, observed forward every session."""
    seen = set()
    pool = []
    for family, title, params in list(STRATEGY_IDEAS) + list(DAILY_IDEA_OVERRIDES.values()):
        for fast, slow in params:
            s = Strategy(f'{family} · {fast}/{slow}', family, fast, slow)
            key = (s.family,s.fast,s.slow)
            if key not in seen:
                seen.add(key)
                pool.append(s)
    return pool

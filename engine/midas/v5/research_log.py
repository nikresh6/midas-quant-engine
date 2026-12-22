"""Every design trial, including the ones that failed.

The deflated Sharpe hurdle is only meaningful if the number of attempts is
honest. Add a row whenever a v5 rule, parameter or universe is evaluated on
historical data and could have influenced a design choice.
"""
TRIALS = (
    {'id': 'T0', 'date': '2026-12-22', 'subject': 'analog-v1 with corrected costs',
     'question': 'Did charging a 16 bp round trip every invested day (about 40% a year) hide a good model?',
     'data': 'S&P 500 and Nasdaq Composite indices, 1999-2018, eight 5-year windows, last 45% out of sample',
     'result': 'No. With costs charged only on turnover it still trailed buy-and-hold in every window (Sharpe -1.24 to 0.05 against -0.43 to 1.42).',
     'decision': 'Do not patch the constant. Keep the old model frozen as a control and build a different challenger.', 'variants': 2},
    {'id': 'T1', 'date': '2026-12-22', 'subject': 'Signals earn exposure, starting from cash',
     'question': 'Can trusted trend, breakout, pullback and relative-strength rules build a portfolio up from cash?',
     'data': 'Two US indices 1999-2018, five factor ETFs 2014-2022, five large US stocks 1990-2022 (survivorship bias)',
     'result': 'Small drawdowns (-6% to -10%) but lower Sharpe than its own risk-matched static portfolio on all three sets (0.41 v 0.49, 0.59 v 0.71, 0.81 v 0.90).',
     'decision': 'Rejected. Reverse the burden of proof.', 'variants': 1},
    {'id': 'T2', 'date': '2026-12-22', 'subject': 'Hold a risk-balanced portfolio; timing must earn the right to leave',
     'question': 'Does cutting exposure only where standing aside has already paid improve on static risk balancing?',
     'data': 'Same three sets as T1',
     'result': 'Statistically indistinguishable from static risk balancing (Sharpe 0.50 v 0.49, 0.69 v 0.71, 0.90 v 0.90). Better drawdown than equal-weight buy-and-hold in all three.',
     'decision': 'Adopted as a shadow model. Volatility balancing is the supported part; timing skill is unproven.', 'variants': 1},
    {'id': 'T3', 'date': '2026-12-22', 'subject': 'Nearest historical analogues as a one-month forecast',
     'question': 'Do the ten most similar past states predict the next month better than the plain historical average?',
     'data': 'S&P 500 index (198 tests), a momentum ETF (67), one stock (355)',
     'result': 'No. Out-of-sample R-squared was negative each time (-0.22, -0.16, -0.13).',
     'decision': 'Analogues are shown as context with their skill score. They never size a trade.', 'variants': 1},
)


def legacy_trials():
    """Every v1-v4 seed parameter set was compared on each of the five ETFs."""
    from ..research import all_candidates
    return 5*len(all_candidates())


def total_trials():
    return legacy_trials()+sum(t['variants'] for t in TRIALS)

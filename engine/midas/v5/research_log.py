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
    {'id': 'T4', 'date': '2026-12-22', 'subject': 'The frozen v5 model on the five ETFs it trades',
     'question': 'With every rule fixed beforehand, does timing add anything on the real SPY, QQQ, IWM, TLT and GLD history?',
     'data': 'Dividend-adjusted daily prices from Yahoo, first scored session 2006-11-20, last 2026-12-21 (5,052 sessions)',
     'result': 'No. Sharpe 0.93 with timing and 0.93 without it; no rule holds any trust today. Risk balancing had a shallower worst fall than equal-weight hold (-20.6% v -28.6%) but earned less (8.7% v 10.5% a year).',
     'decision': 'No rule changed. Expect the adaptive and no-timing books to match until a rule earns trust.', 'variants': 1},
    {'id': 'T5', 'date': '2026-12-22', 'subject': 'analog-v1 on the five ETFs it trades',
     'question': 'Does the live matching model do better on real ETFs than it did on the indices in T0?',
     'data': 'Same prices as T4, two 2,600-session windows for each ETF, last 45% of each out of sample',
     'result': 'No. It trailed buy-and-hold in all ten windows, with costs as charged and with costs only on turnover.',
     'decision': 'Same as T0: keep it frozen as a control.', 'variants': 1},
    {'id': 'T6', 'date': '2026-12-23', 'subject': 'A loss brake on the ETF fund',
     'question': 'Does halving the holdings after a 12% fall, until the fall is under 8% or 60 sessions pass, make the risk-balanced portfolio better?',
     'data': 'Same prices as T4, with one set of limits chosen beforehand',
     'result': 'No. It earned 8.51% a year against 8.85% without the brake, with a slightly lower Sharpe (0.93 v 0.95) and no shallower worst fall (-21.0% v -20.7%). It sold after falls and missed the start of recoveries.',
     'decision': 'Rejected. The live fund has a stop only at a 25% fall, deeper than anything in this test, so it acts only when something is unlike the past.', 'variants': 1},
    {'id': 'T7', 'date': '2026-12-23', 'subject': 'Same-day trading with the delay MiDAS really has',
     'question': 'Would the intraday rule have earned money on SPY and QQQ if each decision came 16 to 20 minutes late?',
     'data': '5-minute prices from Alpaca, January 2019 to November 2026, replayed by the live server because only it holds the data',
     'result': 'Not known when this was written. The rule, delay, costs, dates and pass mark were fixed first. The ETF page shows the result once the replay ends.',
     'decision': 'It gets no money unless it passes, then survives 60 live sessions, then a small pilot. At most 10% of the ETF fund.', 'variants': 1},
    {'id': 'M1', 'date': '2026-12-23', 'subject': 'Can the relationship learner be fooled? (simulated events, not market data)',
     'question': 'When the truth is known, how often does it announce a relationship that does not exist, and how many cases does it need to find a real one?',
     'data': 'Six simulated settings, 40 worlds each, up to 16,000 events a world, fat tails and shared market shocks',
     'result': 'It announced nothing false in 240 worlds. Ordinary regression announced about 17 false relationships in each large world. The price is patience: a planted 250 bp pair was found in 55% of worlds, after about 470 cases, and a planted 100 bp pair was never found. Rerun with the larger shared shock measured in H1.',
     'decision': 'Adopted. Earlier drafts were rejected here: a fixed bonus for a second signal, and a same-day discount that found nothing at all. Expect live data alone to need years.', 'variants': 0},
    {'id': 'H1', 'date': '2026-12-23', 'subject': 'Insider purchases and federal contracts, alone and together',
     'question': 'Do they, their context, or their combination say anything about the next 20 sessions against SPY?',
     'data': '74,303 real events at 1,923 companies, 2010 to 2026, from SEC and USAspending bulk records, each used only after it was public. Only companies still listed. The design was committed before any outcome was computed',
     'result': 'Nothing passed, out of 20 relationships it could test. After an insider purchase near a contract, the average was +0.16% (likely range -0.39% to +0.71%). Judging signals predicted slightly worse than assuming no effect. A contract large for the company leaned positive (+72 bp), but so did the same companies six months later (+60 bp).',
     'decision': 'Kept at a quarter of its weight as a starting point, which makes the company model harder to convince. The shared daily shock was set too small (900 against 1,317 measured), so it was raised to 1,300 and the study rerun, with the same outcome. A past lean that the six-month-later check also shows is no longer called possible.', 'variants': 2},
)


def legacy_trials():
    """Every v1-v4 seed parameter set was compared on each of the five ETFs."""
    from ..research import all_candidates
    return 5*len(all_candidates())


def total_trials():
    return legacy_trials()+sum(t['variants'] for t in TRIALS)

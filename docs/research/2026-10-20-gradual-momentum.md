# Gradual information and momentum, 2026-10-20

## Decision

**Rejected for promotion on all five ETFs. No evidence of a deployable edge.**

Exact repository identity was verified as `nikresh6/midas-quant-engine`, ID
1421413475. This independent proposal is based on main commit
`636eecc399c243825f647bcbc0c1caeed46fb221`.

Dashboard: https://midas-quant-engine-git.vercel.app

Existing backend: https://midas-quant-engine.onrender.com

**Not yet deployed.** This branch is a research proposal. No merge, deployment,
production database write, forward-history backfill or order was performed.
Open PRs #5, #6 and #10 were reviewed for strategy history and remain untouched.
Their unapproved implementations are not imported. If multiple research PRs are
accepted, reconcile their dated entries and core additions without deleting history.

## Economic hypothesis and distinction

Da, Gurun and Warachka, *Frog in the Pan: Continuous Information and Momentum*,
Review of Financial Studies 27(7), 2171-2218, published February 5, 2014:

- Author-produced accepted version and abstract:
  https://digitalcommons.chapman.edu/business_articles/115/
- Publisher DOI: https://doi.org/10.1093/rfs/hhu003

Their individual-stock evidence motivates the possibility that frequent gradual
information draws less attention and produces stronger continuation than dramatic
discrete information. This ETF adaptation uses return signs as a price-path proxy.
It does not measure actual news or attention, identify a causal mechanism in ETFs,
replicate their cross-sectional portfolios, or inherit their reported performance.

The new family conditions positive formation returns on signed-day breadth,
excluding recent returns. Unlike the existing absolute-momentum template, two
paths with the same formation gain can produce different decisions. Unlike
variance-ratio persistence, it measures neither serial autocorrelation nor a Z
statistic. Unlike the pending reversal, volatility and calendar proposals, it
does not depend on a shock, volatility regime or month boundary. Many small
positive days are only a proxy for gradual information; the rule does not cap
the magnitude of any one jump.

## Frozen specification

At completed close t, set e = t - 5. Examine exactly L close-to-close returns
from closes e-L through e. Hold long for the next research return only when:

1. Close[e] > Close[e-L].
2. 5 * (number of positive returns - number of negative returns) >= L.

The second condition is signed-day imbalance of at least 20%. With no unchanged
days, that means at least 60% positive days. Unchanged returns remain in the
denominator and contribute neither sign. Integer arithmetic defines the exact
threshold. Warmup is L+5 completed return intervals. Positions are binary
long/cash and are recomputed at every close without persistent hidden state.

Immutable entry: `DAILY_IDEA_OVERRIDES['2026-10-20']`, family
`gradual_momentum`, grid `(skip, formation returns)` = `(5,63)`, `(5,126)`,
`(5,189)`. Here fast means skipped bars and slow means return count, not two
moving averages. The threshold and grid were set before performance evaluation
and were not retuned after failure.

The tested economic hypothesis is daily. Existing registry plumbing can also
evaluate the family on hourly bars, where the parameters count hourly returns.
Such exploratory reports remain separate and do not validate the daily hypothesis
or authorize hourly trading.

## Actual source data and evaluation

Retrieved 4,760 real Alpaca IEX daily OHLCV bars, 952 for each of SPY, QQQ, IWM,
TLT and GLD, January 3, 2023 through October 19, 2026. The export contains one
additional completed session relative to prior proposals. The rest overlaps
previous research. No observation is manufactured or counted as forward evidence
for this new family.

Raw connector response SHA-256:
`4160b2a07fad62c112f789c533133b97cdae56fd63a952e2df07c593028c9bf3`.

The raw export is not committed. Its adjustment setting is unspecified by the
connector and has not been verified, unlike the engine's explicit direct-feed
adjustment request. Dividend, split, provider-revision and IEX-versus-consolidated
differences can affect results. The hash identifies the exact bytes used, but a
future refetch need not reproduce those bytes.

Each ETF's first 523 prices, through February 3, 2025, determine its window using
the existing two chronological training-validation folds. Selection never sees
the remaining 45%. The holdout contains 429 close-to-close returns ending
February 4, 2025 through October 19, 2026. All five assets are reported without
choosing an asset using holdout performance. IWM and TLT have no informative
training candidate, so their first registered window is a diagnostic fallback,
not an optimized winner.

This preserves chronological parameter-selection insulation. Because historical
periods have already been examined across hypotheses, this is **not a pristine,
research-program-wide untouched holdout**. It is also not independent forward
evidence, a multiple-testing-adjusted significance claim or a portfolio backtest.

| ETF | Reported L | Informative training | Holdout entries | Net holdout return | Existing baseline return | Holdout drawdown | Stress Sharpe p05 |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| SPY | 63 | Yes | 8 | 6.46% | 28.16% | -4.28% | -0.513 |
| QQQ | 63 | Yes | 11 | 1.92% | 38.57% | -8.55% | -0.750 |
| IWM | 63 | No | 7 | -1.59% | 21.17% | -5.97% | -1.161 |
| TLT | 63 | No | 0 | 0.00% | -9.93% | 0.00% | Not computed |
| GLD | 63 | Yes | 10 | 22.80% | 45.98% | -17.92% | -0.491 |

Actually ran 10,000 existing moving-block bootstrap stress simulations for each
of SPY, QQQ, IWM and GLD, 40,000 total, block length 10, seed 2026. IWM stress
is diagnostic because training failed. TLT correctly skips absolute-return
stress with null quantiles because it has no holdout trades. Existing stress
includes its randomized adverse return drag. These are conditional resamples,
not independent backtests or probabilities of future profit.

All invested cases fail positive stressed Sharpe and baseline-Sharpe comparison.
GLD also fails the historical 15% research drawdown gate. IWM fails informative
training, positive return and two-positive-fold gates. TLT fails training,
activity, positive return and stress gates. The unchanged 8% pause and 10%
liquidation rules are separate paper-sleeve controls.

## Ablation, allocation and execution checks

The reproducible validation script adds reporting-only controls after parameters
are locked. Controls cannot feed selection or override production gates:

- Buy-and-hold on identical close-return dates, using the full-path accounting.
- Same-window, same-skip positive momentum with the breadth condition removed.
- A single initial ETF allocation equal to training-validation exposure, with
  the remainder in zero-interest cash. It pays initial assumed cost and then
  keeps fixed units. Allocation is never matched to holdout exposure and no
  free daily rebalancing is assumed.

The existing pipeline baseline amortizes eight basis points across the holdout.
The separate full-path buy-and-hold control paid its entry before the holdout.
These deliberately identified accounting differences slightly change returns.

Ordinary momentum without breadth returned 15.46% for SPY, 11.12% for QQQ,
29.40% for IWM, -8.66% for TLT and 54.21% for GLD. The breadth condition
does not demonstrate a positive incremental edge. TLT's cash outcome has no
trade evidence and cannot establish useful skill by avoiding this one loss.

Actually ran 10,000 paired moving-block resamples for each of three controls
on each of five ETFs, 150,000 paired comparisons in addition to the 40,000
absolute-return stress simulations. Date-paired mean excess-return intervals
retain candidate/control dependence. No control comparison has a positive
5th-percentile mean-excess bound. Against plain momentum, IWM and GLD even have
negative 95th-percentile bounds in this conditional sample. These exploratory
intervals are not corrected for repeated hypothesis testing and are not new
promotion gates.

Locked-parameter close-return checks use 8, 16 and 32 bps per position transition,
plus one extra completed bar of latency. A separate next-open diagnostic decides
after close t, changes position at open t+1 and earns open t+1 to open t+2.
Its 428 holdout returns begin with an entry opportunity February 4 and a first
return ending February 5. It excludes the close-to-next-open gap before entry.

| ETF | Next-open return, 8 bps | Next-open return, 32 bps |
| --- | ---: | ---: |
| SPY | 5.95% | 1.96% |
| QQQ | 2.30% | -2.97% |
| IWM | -2.31% | -5.54% |
| TLT | 0.00% | 0.00% |
| GLD | 21.90% | 16.49% |

These checks assume bar prices and specified costs. They are not attainable-fill
proof, quote/spread models, market-impact models or paper-account profits. No
end-of-sample forced liquidation is assumed. Lower returns can also reflect
lower exposure, so raw return differences alone do not establish alpha.

## Actual software validation

Unchanged main baseline: 74 tests passed, one existing dependency deprecation
warning. Final command from `engine/`: `PYTHONPATH=. python -m pytest -q`.
Final result: **112 passed**, the same warning. Required existing dependencies
and pytest were installed locally after initial missing-package collection
errors. No dependency manifest was changed.

New regressions use synthetic prices only in isolated tests. They cover an
independent scalar oracle for every declared horizon, exact threshold and zero
handling, same-total-gain/different-path behavior, skipped recent information,
warmup, prefix and scale invariance, invalid inputs, next-return shifts,
transition costs, next-open timing, fixed-unit allocation accounting, paired
bootstrap alignment, valid and rejected source exports, first-55%-only calls,
unchanged training results after holdout perturbation, append-only metadata,
bounded candidate pools, sparse-stress suppression and forward-only SQLite
observations. Existing paper guards and scheduler tests remain enabled.

Reproduce from a real connector export using:

```sh
cd engine
PYTHONPATH=. python scripts/validate_gradual_momentum.py /path/to/export.json
```

Exact metrics, folds, trials, benchmark intervals and execution diagnostics are
in `2026-10-20-gradual-momentum-validation.json`.

No pipeline, learning objective, threshold, paper controller, storage schema,
frontend, hosting, worker, schedule, GitHub Actions, environment or secret changes.
First-55% training, chronological OOS, 10,000-finalist requirement, 60 independently
observed forward sessions, $1,000 hard paper cap, 8%/10% rules, dual opt-ins,
long-only cash budgeting and permanent live-money prohibition are preserved.

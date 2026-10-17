# 2026-10-17: isolated downside-shock reversal

Status: RESEARCH_ONLY. All five ETF evaluations failed the research gates.
Not yet deployed. No orders, fills, account returns or forward observations are
claimed by this report.

Repository identity verified before work: `nikresh6/midas-quant-engine`,
repository ID `1421413475`. Reviewed main commit
`34c94765d14256b71e2627990786f5b0d50a08c9`, including core, research, learning,
pipeline, Alpaca, storage, paper controller, six test modules, recent commits and
the October 16 research report. No AGENTS.md exists in its current tree.

The correct dashboard is https://midas-quant-engine-git.vercel.app and its
existing backend is https://midas-quant-engine.onrender.com. Neither hosting
configuration nor deployment was changed. This change is proposed by PR only.

## Hypothesis and evidence

An unusually large negative return can reflect temporary selling pressure as
well as new fundamental information. Test whether providing brief long exposure
after an isolated downside shock earns a reversal premium after costs. This is
an inference worth falsifying, not a claim that the observed events are forced
sales or that a close-only model identifies actual liquidity conditions.

Primary research motivating the experiment:

- Bruce N. Lehmann, [Fads, Martingales, and Market Efficiency](https://www.nber.org/papers/w2533),
  NBER working paper 2533 (1988), published in QJE (1990). Its short-horizon
  reversal evidence motivates testing transitory return components. It does not
  establish this particular long-only ETF rule.
- Stefan Nagel, [Evaporating Liquidity](https://www.nber.org/papers/w17653),
  NBER working paper 17653 (2011), published in RFS (2012). It interprets
  short-term equity reversal returns as compensation for liquidity provision
  and links variation to liquidity supply. Our ETF experiment does not replicate
  its portfolio construction, risk exposures or predictors.

This is new to this repository, not new to academic finance. Existing reversion
buys prices below a fast price mean subject to a slow-mean floor. This family
instead identifies an event relative to strictly lagged return dispersion and
uses an explicit finite holding state, no averaging-down and no overlapping
event extension. It has no moving-average, breakout or trend entry condition.

## Frozen specification, before historical evaluation

Immutable registry date: `2026-10-17`. Family: `shock_reversal`.
Exactly three candidates: `(holding bars, reference returns)` = `(1,60)`,
`(3,60)`, `(5,60)`. Previous dated entries remain unchanged.

At completed close t, let r[t] be the current close-to-close log return.
Use the 60 returns strictly preceding r[t] to compute their median m and
median absolute deviation MAD. Let s = 1.482602218505602 * MAD. Enter long if:

```
r[t] < 0 and r[t] < m - 2.5*s
```

The threshold and reference window are fixed, not fitted on the holdout.
No entry is possible without 60 prior returns plus the triggering return.
If dispersion is effectively zero (s <= 1e-12), remain in cash rather than
dividing by an unidentified reference scale.

A close-t signal affects only the t to t+1 research return. Hold for exactly
the candidate's 1, 3 or 5 subsequent returns. Further shocks while held never
extend the position. The exit close must be flat, even if another shock arrives;
a later shock may open a separate position. These are separate entry events,
not a claim of statistical independence. Positions are binary long/cash, with no
shorts, margin or pyramiding. On hourly data the units are bars, not days; the
reported evaluation is daily only.

The existing `walk_forward_optimize` selects the holding horizon separately for
each predeclared ETF. It receives only the earliest 55% for candidate scoring,
including its two non-overlapping chronological validation folds. No OOS asset
winner is selected from this report. Do not reinterpret five asset reports as
five untouched chances to discover a tradeable winner.

## Actual real-data evaluation

Retrieved 2026-10-17 through the connected Alpaca data tool: daily IEX,
ascending, limit 10000, start `2023-01-01T00:00:00Z`, end
`2026-10-17T00:00:00Z`. Returned 951 bars for each of SPY, QQQ, IWM, TLT and
GLD, 4,755 bars total. Each returned series has unique chronological timestamps
and spans 2023-01-03 through 2026-10-16.

No missing observations were filled. No consolidated-feed, corporate-action
adjustment or dividend-total-return guarantee is made: the connector does not
expose an adjustment option. This export can differ from the engine's direct
Alpaca request, which asks for `adjustment=all`. That mismatch limits transfer
of these numbers to production. Raw ETF prices and the existing price-based
baseline are not a full total-return benchmark.

Each series has 523 training prices, 522 training returns and 428 holdout
returns. Training ends at the 2025-02-03 close. Holdout return endpoints run
2025-02-04 through 2026-10-16. The holdout start differs from yesterday's report
because an additional observation changes the proportional split. These are
overlapping historical samples, not independent experiments or a new forward day.

Primary evaluation uses the existing 8 basis point cost per position transition.
The following are unlevered strategy-stream metrics, not $1,000 sleeve profits.
Cash interest, dividends, spreads and actual fills are not modeled.

| ETF | Selected hold | Holdout entries | Active bars | Net total return | Baseline return | Sharpe | Max drawdown | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SPY | 5 | 10 | 50 | 2.79% | 27.61% | 0.210 | -7.88% | -0.715 |
| QQQ | 5 | 11 | 55 | 10.62% | 36.93% | 0.529 | -9.14% | -0.379 |
| IWM | 5 | 7 | 35 | -4.89% | 20.80% | -0.239 | -12.88% | -1.466 |
| TLT | 5 | 7 | 35 | -7.31% | -9.28% | -1.221 | -7.31% | -2.691 |
| GLD | 3 | 14 | 42 | 1.11% | 46.89% | 0.114 | -13.45% | -1.099 |

All training selections were informative under the current fold-activity rules.
All holdouts cleared the minimum five entries and twenty active bars. Therefore
10,000 block-bootstrap simulations actually ran for each ETF, 50,000 total,
with block length 10 and seed 2026. These simulations retain the existing random
path-level cost penalty, including cash periods. They are dependent resamples,
not 50,000 independent historical tests or calibrated profit probabilities.

Every asset failed `stress_positive` and `beats_baseline_sharpe`. IWM and TLT
also failed positive OOS return and the two-positive-fold requirement. None
qualified. TLT's smaller total loss than its baseline is not a pass: its
risk-adjusted result and bootstrap remained poor. No promotion is warranted.

## Sensitivity, with the chosen horizon locked

Without reselection, repeat at 16 and 32 basis points per transition and with
one additional full-bar signal delay. Both are diagnostics, not fitted variants.

| ETF | 8 bps return | 16 bps return | 32 bps return | Extra-bar delay, 8 bps |
| --- | ---: | ---: | ---: | ---: |
| SPY | 2.79% | 1.15% | -2.04% | 7.23% |
| QQQ | 10.62% | 8.60% | 4.67% | 14.72% |
| IWM | -4.89% | -5.95% | -8.05% | 3.87% |
| TLT | -7.31% | -8.35% | -10.39% | -5.45% |
| GLD | 1.11% | -1.13% | -5.47% | 9.23% |

See the JSON for exact values; rounded values here are descriptive. Improved
delayed returns do not justify retuning this dated hypothesis after seeing OOS.
The primary close-to-close model assumes an unavailable exact post-signal close
fill. The extra-bar diagnostic is not an executable next-open fill simulation.
Real paper-order timestamps, spreads, slippage and partial fills remain untested.

## Validation and preserved controls

Actual unchanged-main baseline: `62 passed in 7.89s`. New implementation and
integration suite: `89 passed` using, from `engine/`:

```
PYTHONPATH=. python -m pytest -q
```

Tests include a separate list-based event oracle for all three holding periods;
prefix causality and scale invariance; exclusion of the current shock from its
reference; exact exits; no extension or exit-close reopening; no same-bar loss;
flat reference, positive shocks, invalid prices and horizons; full round-trip
costs; immutable old/new entries; bounded candidate pools; holdout-perturbation
invariance of every training trial; real forward-only recording in isolated
SQLite; and the existing paper-risk regression suite. Two existing tests now
derive the latest eligible dated entry rather than assuming October 16 will
always be the latest on a future date. No activity threshold was relaxed.

The new family starts with no independently observed forward sessions. Existing
60-session shadow eligibility remains mandatory. The $1,000 hard paper cap,
8% new-risk pause, 10% drawdown exit, per-position/gross cash limits, two explicit
paper opt-ins and permanent live-money prohibition remain unchanged. No actual
paper run was invoked and no broker credentials were inspected or changed.

No runtime pipeline, storage schema, learning rules, dependency manifest, CI,
frontend, hosting, worker, service, schedule, secrets or execution setting changed.
No auto-merge or deployment is authorized by these results.

## Audit and reproduction

Full metrics, training candidate trials, boundaries, folds, gates, sensitivity
and stress results are in
[2026-10-17-shock-reversal-validation.json](2026-10-17-shock-reversal-validation.json).
Reproduce from the same connector JSON export, from `engine/`:

```
PYTHONPATH=. python scripts/validate_shock_reversal.py /path/to/export.json
```

Input SHA-256:
`1330f92133a4b0b5ab53c969377e0be43a7c0db9401bcd2fe3c56eb8b3dc8ca6`.
The raw export is not committed. Later provider revisions or different JSON
serialization can change its hash; a new retrieval is a new sample unless the
original export is retained. The script performs no network request, production
database write or broker operation and refuses bars after this dated cutoff.

Limitations: the negative-shock mechanism is not identified from closes alone;
news-driven declines can continue rather than reverse. MAD estimates vary by
regime; sparse IEX prints can create false jumps. Multiple family trials,
overlapping samples, repeated daily holdout reuse and cross-symbol production
ranking all create selection-bias concerns. Entries can remain correlated even
when they do not overlap. The constant 252-period annualization is appropriate
only for daily results here, not hourly outputs. A small positive point estimate
does not establish an edge, and these failed gates should not be bypassed.

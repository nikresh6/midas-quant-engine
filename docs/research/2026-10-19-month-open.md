# 2026-10-19: observed month-opening calendar timing

Status: RESEARCH_ONLY. All five ETF evaluations failed required gates. Not yet
deployed. No orders, fills, account profits or new forward sessions are claimed.

## Identity, prior review and current baseline

Verified `nikresh6/midas-quant-engine`, owner `nikresh6`, repository ID
`1421413475`, before other task work. Reviewed main
`636eecc399c243825f647bcbc0c1caeed46fb221`: core, research, learning, pipeline,
storage, broker and paper controls, diagnostics, current tests, recent commit
history and prior strategy history. No AGENTS.md exists in the current tree.

The baseline now includes strategy-catalog diagnostics, per-variant holdout
reporting and research-recovery safeguards. Those features are preserved. Main
still contains only the October 16 dated hypothesis. The October 17 and 18
research PRs, #5 and #6, remain open and untouched. This is an independent branch
from current main, not a merge or rewrite of those unapproved hypotheses. If
several research PRs are accepted, reconcile registry/core edits without deleting
earlier dated entries or rewriting scored results.

Correct dashboard: https://midas-quant-engine-git.vercel.app

Existing backend: https://midas-quant-engine.onrender.com

No hosting setting, production deployment, execution flag or secret changed.
No other application, repository or hosting project was accessed for this work.

## A calendar hypothesis, not another price template

Test whether the days immediately after an observed calendar-month rollover
have a different return distribution from ordinary sessions. This family uses
real timestamps rather than price trend, breakout, reversal or volatility state.
It is new to this repository, not a new academic discovery.

John J. McConnell and Wei Xu, [Equity Returns at the Turn of the Month](https://rpc.cfainstitute.org/research/financial-analysts-journal/2008/equity-returns-at-the-turn-of-the-month),
Financial Analysts Journal 64(2), 2008, document historical month-turn return
concentration. That motivates a falsifiable timing test. Their abstract also
states that measured trading volume or net equity-fund flows do not explain
the effect. This experiment therefore does not claim to identify institutional
flows or prove a fund-flow mechanism.

Our rule is deliberately NOT a replication of the usual last-session plus
first-sessions month-turn window. It waits until the first new-month bar has
actually closed. It cannot retroactively earn the first session's return, and
does not use future observations to identify the previous month's last session.
The published anomaly may be concentrated in returns that this causal variant
misses. Older historical evidence is not proof of a current ETF edge, especially
for TLT and GLD outside the paper's equity setting.

## Frozen specification

Immutable registry date `2026-10-19`, family `month_open`, candidates
`(fast, slow)` = `(1,7)`, `(3,7)`, `(5,7)`. Here fast means subsequent daily
returns held; slow is the fixed seven-calendar-day data-gap guard, NOT a moving
average or a price-history lookback. The grid and guard were fixed before the
real-data evaluation and were not changed after results.

Convert real timezone-aware provider timestamps to New York session dates.
Require one strictly ordered, unique local date per price. Missing, malformed,
naive, duplicate-date or intraday timestamp inputs raise an error. Never invent
dates from array positions. The first supplied bar never proves a month open.

At completed daily close t, compare its session date with the preceding observed
date. Enter only if all of these conditions hold:

- The month ordinal advances by exactly one, including December to January.
- At most seven calendar days elapsed since the preceding observation.
- The new observation's day of month is at most seven.

Hold long for exactly 1, 3 or 5 subsequent observed daily returns, then cash.
A gap exceeding seven days clears the holding state at the next observed close.
A skipped month or suspiciously late month-start observation cannot open a trade.
These checks are data-quality guards, not a complete exchange holiday calendar.
A missing early-month bar can still make the first observed session different
from the actual first exchange session. That limitation is not hidden.

Positions are binary long/cash, never shorts or margin. The signal at t affects
only the research return from t to t+1. Fixed finite holding duration bounds
initialization dependence; tests verify agreement after a six-bar burn-in when
the left edge of the provided history is truncated. This avoids an indefinite
neutral-band state like the separate, pending hysteresis experiment.

This strategy is daily-only. Hourly research explicitly excludes it and retains
the existing price-family controls. Intraday bars must not be miscounted as daily
sessions. No schedule or research period timing was changed.

## Timestamp integration and existing learning rules

Optional timestamp parameters are added to core signal/backtest/train/split
helpers and the training optimizer. Existing price-only families keep their old
behavior. Calendar candidates require aligned timestamps. Training slices both
prices and dates to the first 55% before candidate scoring. OOS dates and returns
cannot affect any training trial, tested by perturbing both holdout inputs.

Pipeline evaluation passes actual completed-bar timestamps to the new family,
including each variant's reporting-only holdout. The winner is still locked by
the existing train-only fold objective first. Forward observation receives the
same actual bar dates. Recovery's `record_signals=False` path continues resolving
only existing observations and never backfills a new calendar strategy's history.
No schema or data-feed credential change is needed.

The standalone research helper also accepts timestamps, but retains its existing
train-score objective. All primary numbers below use the pipeline's unchanged
two chronological training folds, not the standalone helper or OOS selection.

## Actual historical data

Fresh Alpaca connector request on 2026-10-19: SPY, QQQ, IWM, TLT and GLD;
daily IEX, ascending, limit 10000; start `2023-01-01T00:00:00Z`; end
`2026-10-19T00:00:00Z`. The first request returned an internal error. A retry
succeeded with 951 bars per ETF, 4,755 total, from 2023-01-03 through 2026-10-16.
Only the successful returned data was used. No missing prices, dates or fills
were generated.

No new session had closed since Friday at retrieval time. This is another
hypothesis on reused historical sessions, not new independent forward evidence.
The connector does not expose adjustment controls; no corporate-action or
dividend-total-return guarantee is made. Its output may differ from the engine's
direct `adjustment=all` request. IEX is not a consolidated feed, and the existing
price-based baseline is not a dividend-inclusive fund benchmark.

Each ETF has 523 training prices and 522 training returns, ending at the
2025-02-03 close. The holdout has 428 returns ending 2025-02-04 through
2026-10-16. The holding horizon is selected separately on each asset's training
folds. All five assets are reported without using holdout results to choose an
asset. Per-variant holdout diagnostics remain reporting-only.

## Observed results and stress

Primary cost: 8 basis points per position transition. Cash earns zero; these are
unlevered strategy-stream returns, not dollar sleeve profits or audited fills.

| ETF | Selected hold | OOS entries | Active bars | Net total return | Baseline return | Sharpe | Max drawdown | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SPY | 5 | 21 | 105 | -2.41% | 27.61% | -0.119 | -15.55% | -1.564 |
| QQQ | 5 | 21 | 105 | 3.88% | 36.93% | 0.251 | -17.18% | -1.188 |
| IWM | 3 | 21 | 63 | 1.29% | 20.80% | 0.129 | -11.34% | -1.256 |
| TLT | 3 | 21 | 63 | -0.80% | -9.28% | -0.098 | -3.88% | -2.324 |
| GLD | 5 | 21 | 105 | 26.66% | 46.89% | 1.213 | -6.46% | -0.232 |

All training selections were informative under existing rules, and each holdout
cleared five entries and twenty active bars. Actually executed 10,000 moving-block
bootstrap simulations per ETF, 50,000 total; block length 10, seed 2026. The
existing random path-level cost penalty also applies to cash periods. These are
dependent resamples, not 50,000 independent backtests or profit probabilities.

Every fifth-percentile Sharpe was negative. GLD's favorable point-estimate
Sharpe did not survive the required confidence gate. SPY also failed positive
return, research drawdown and baseline-Sharpe gates. QQQ failed research drawdown
and baseline Sharpe. IWM failed baseline Sharpe. TLT failed positive return and
two-positive-fold checks. All five failed at least one gate; none is promoted.

Although there are 428 daily holdout returns, there are only 21 monthly entry
events. Those events are not necessarily independent across assets or regimes.
The existing ten-bar bootstrap does not preserve complete calendar months or
all seasonal dependence. Its output is a screening diagnostic, not definitive
inference about a seasonal anomaly. The fixed gates were not weakened to make
this calendar hypothesis qualify.

## Sensitivity with parameters locked

Higher transition costs and an additional full-bar delay use the same selected
holding horizon. These diagnostics were not used to select a replacement rule.

| ETF | 8 bps return | 16 bps return | 32 bps return | Extra-bar delay, 8 bps |
| --- | ---: | ---: | ---: | ---: |
| SPY | -2.41% | -5.63% | -11.77% | 0.91% |
| QQQ | 3.88% | 0.45% | -6.08% | 4.97% |
| IWM | 1.29% | -2.05% | -8.41% | -12.03% |
| TLT | -0.80% | -4.08% | -10.33% | -6.48% |
| GLD | 26.66% | 22.48% | 14.51% | 24.98% |

Close-to-close backtesting assumes an exact post-signal closing fill that is not
actually available after observing that close. A full extra-bar delay is not a
next-open execution simulation and does not model spreads, slippage, partial
fills, holidays or missing-session exits. The existing forward shadow engine
uses a more conservative 8-bps-per-held-session convention, rather than these
per-transition backtest costs. Both conventions remain unchanged.

## Tests, safety and review status

Actual unchanged-main baseline: `74 passed, 1 warning in 3.29s`. Implemented
suite: `102 passed, 1 warning`, using from `engine/`:

```
PYTHONPATH=. python -m pytest -q
```

The warning is the same preexisting Starlette TestClient/httpx deprecation under
the installed local test dependencies, not a new strategy failure.

Tests cover exact entry/exit horizons, independent event intervals, year rollover,
New York versus UTC month boundaries, suspicious gaps, missing/naive/intraday/
duplicate or unordered timestamps, invalid horizons, price-scale and price-path
independence, prefix causality, bounded initialization, next-bar returns and
turnover, first-55%-only price/date slices, unchanged training trials under joint
OOS perturbation, standalone and pipeline timestamp paths, daily-only filtering,
per-variant holdout reporting, immutable registry, bounded candidate pools and
forward/catchup behavior in isolated SQLite. Existing observability, recovery,
authorization and paper-risk tests remain enabled.

Two existing registry integration tests derive the latest eligible dated entry
rather than assuming October 16 remains latest forever. The October 16 entry,
prior scored history and open PRs #5/#6 were not changed.

Preserved: first-55% training, chronological OOS, fold and minimum-trade gates,
10,000-finalist stress requirement, 60 independently observed forward sessions,
$1,000 hard paper cap, 8% new-risk pause, 10% drawdown exit, long-only cash limits,
dual explicit paper opt-ins and permanent prohibition of live-money trading.
No actual paper cycle, production database write, broker order, merge or production
deployment was invoked. Synthetic test observations are not real forward evidence.

The UI, diagnostics, order controller, database schema, dependency manifests, CI,
worker, recovery leases, schedules, hosting, environment values and secrets were
not changed. Only necessary signal/date propagation, registry, tests and local
validation artifacts are proposed. This PR is not permission to deploy or trade.

## Reproduction and limitations

Full trials, holdout diagnostics, folds, boundaries, gates, stress and sensitivity:
[2026-10-19-month-open-validation.json](2026-10-19-month-open-validation.json).
From `engine/`, using the original Alpaca connector JSON export:

```
PYTHONPATH=. python scripts/validate_month_open.py /path/to/export.json
```

Input SHA-256:
`460fbeb6fae221980141f3d7145ae13bbf85f0e1e4942976ec664a385636e7ad`.
The raw export is not committed. Provider revisions and different serialization
can change a later export; exact reproduction needs the original bytes. The
script never generates dates or prices, makes network requests, places orders,
or writes to production storage. It rejects later-session data for this dated
pre-open check.

Repeated historical reuse, multiple family trials and the existing production
cross-symbol ranking create selection bias. No transaction-flow mechanism is
identified. Calendar effects can disappear, and risk reduction can simply reflect
less time invested. The current 252-period annualization is used only for daily
results here. No durable, independently verified or deployable edge is established.

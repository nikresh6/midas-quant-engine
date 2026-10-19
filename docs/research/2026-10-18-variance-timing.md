# 2026-10-18: variance-cooldown timing with hysteresis

Status: RESEARCH_ONLY. None of the five ETF evaluations qualified. Not yet
deployed. No orders, fills, account profits or forward observations are claimed.

## Repository review and scope

Verified owner/name exactly `nikresh6/midas-quant-engine`, repository ID
`1421413475`, before other task work. Reviewed main commit
`34c94765d14256b71e2627990786f5b0d50a08c9`: core, research, learning, pipeline,
Alpaca, storage, paper controller, all six existing test modules, recent commits
and prior strategy reports. No AGENTS.md exists in the current repository tree.

Main contains the October 16 variance-ratio hypothesis and five original template
families. [PR #5](https://github.com/nikresh6/midas-quant-engine/pull/5), the
October 17 downside-shock hypothesis, is still open and unmerged. Its source,
date entry and results have not been changed. Today's independent branch is
based on main, not on that unapproved branch. Its core/registry edits may need
manual reconciliation if both PRs are eventually accepted. Neither prior date
should be deleted or rewritten during reconciliation.

Correct dashboard: https://midas-quant-engine-git.vercel.app

Existing backend: https://midas-quant-engine.onrender.com

Neither deployment nor hosting configuration was changed. No other application,
repository or hosting project was accessed or modified for this task.

## A different, falsifiable hypothesis

Test whether equity risk can be held more efficiently after realized variation
contracts relative to an older reference, and reduced when it expands. Unlike
the existing volatility-filtered breakout, this rule has no breakout, price
trend or positive-drift condition. Unlike variance-ratio persistence, it tests
the level of recent squared returns, not return autocorrelation. Unlike the
pending shock-reversal experiment, it does not buy a negative return event.

Primary research motivating, and challenging, the experiment:

- Alan Moreira and Tyler Muir, [Volatility Managed Portfolios](https://www.nber.org/papers/w22208),
  NBER working paper 22208 (2016), published in the Journal of Finance (2017).
  Their research motivates reducing risk in high-volatility environments. This
  binary, unlevered ETF rule is not a replication of their factor portfolios or
  a claim that their alphas transfer to these ETFs.
- Scott Cederburg, Michael S. O'Doherty, Feifei Wang and Xuemin Yan,
  [On the performance of volatility-managed portfolios](https://www.lehigh.edu/~xuy219/research/COWY.pdf),
  Journal of Financial Economics 138 (2020), 95-117. Their broader tests find
  no systematic direct outperformance and warn that attractive in-sample
  combinations may not translate to real-time gains. Accordingly, this test
  uses fixed thresholds and does not fit full-sample risk scaling or combine
  winners using OOS-optimal weights.

The hypothesis is new to this repository, not a new academic discovery.
Relative-volatility timing can miss rebounds, hold a slowly declining asset,
or reduce total return without reliably improving risk-adjusted outcomes.
The two thresholds are research design choices, not estimates from these papers.

## Frozen specification

Date-keyed family `variance_timing`, immutable date `2026-10-18`, candidates
`(fast, slow)` = `(10,126)`, `(20,126)`, `(40,126)`. Thresholds were fixed before
the historical evaluation, and were not altered after seeing results.

At completed close t, calculate log returns for the most recent 126 returns.
The recent window is the last fast returns. The reference is the preceding
126-fast returns, with no overlap between the two windows:

```
recent = mean(log_return[t-fast:t] ** 2)
reference = mean(log_return[t-126:t-fast] ** 2)
ratio = recent / reference

from cash: enter when ratio <= 0.75
while long: exit when ratio >= 1.25
between thresholds: retain the previous position
```

These are second moments of log returns, a discrete realized-variation proxy,
not a demeaned sample-variance estimator. A price jump raises this statistic
regardless of direction. This distinction matters if drift is large.

Both windows must have identifiable positive variation. If either mean squared
return is <= 1e-24, force cash. All prices must be finite, positive and
one-dimensional, and horizons must be valid integers. A position cannot begin
before 126 returns, or 127 observed closes. The initial position is cash.

Positions are binary long/cash. There is no leverage, shorting, averaging down,
fitted normalizer or continuous allocation that the paper controller would
silently ignore. Signal t earns only the subsequent t to t+1 research return.
Current-bar returns cannot be earned retroactively. On hourly data, these
horizons are hourly bars, not trading days; only daily data is evaluated here.

The unchanged learning routine selects fast separately for each predeclared
ETF using only the first 55% of prices and its two chronological train-only
validation folds. Every holdout is reported. No ETF is chosen on OOS performance.

## Actual data and held-out results

Fresh Alpaca connector retrieval on 2026-10-18: symbols SPY, QQQ, IWM, TLT and
GLD; daily IEX; ascending; limit 10000; start `2023-01-01T00:00:00Z`; end
`2026-10-18T00:00:00Z`. Returned 951 bars per ETF, 4,755 total, spanning
2023-01-03 through 2026-10-16, with unique ascending timestamps.

There have been no new trading sessions since Friday. This is another model
evaluation on a reused historical period, not new forward performance. Provider
revisions remain possible. No missing bars or prices were filled or generated.

The connector does not expose an adjustment option. These results therefore
have no verified corporate-action or dividend-total-return adjustment, and can
differ from the engine's direct `adjustment=all` request. IEX-only prints are not
the consolidated market. The existing price-based baseline is not a total-return
fund benchmark. These limitations prevent treating the export as an exact
production-feed replication.

Each series uses 523 training prices and 522 training returns, ending at the
2025-02-03 close. The 428-return holdout ends 2025-02-04 through 2026-10-16.
Primary transaction cost is 8 basis points per position transition. Cash earns
zero; dividends, actual spreads, fill timing and partial fills are not modeled.
Metrics describe an unlevered strategy stream, not dollar profits on the paper
sleeve or audited account returns.

| ETF | Selected fast | Holdout entries | Active bars | Net return | Baseline return | Sharpe | Max drawdown | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SPY | 20 | 5 | 252 | 15.96% | 27.61% | 0.985 | -6.63% | -0.172 |
| QQQ | 10 | 8 | 227 | 1.69% | 36.93% | 0.142 | -14.94% | -0.974 |
| IWM | 10 | 7 | 294 | 3.32% | 20.80% | 0.203 | -13.53% | -0.973 |
| TLT | 20 | 3 | 293 | 1.84% | -9.28% | 0.163 | -9.20% | Not computed |
| GLD | 20 | 5 | 252 | 18.16% | 46.89% | 0.672 | -25.51% | -0.809 |

All train selections were informative under the existing fold/trade rules. TLT
had only three holdout entries, below the required five, despite many active
bars. Its stress test was correctly skipped, and quantiles remain null. No
independent-trade threshold was weakened to make it qualify.

Actually executed 10,000 moving-block bootstrap simulations for each of SPY,
QQQ, IWM and GLD, 40,000 total. Block length 10, seed 2026. Each uses the existing
additional random path-level cost penalty, including cash periods. These are
dependent resamples, not 40,000 independent historical tests. A ten-bar block
does not fully capture potentially longer volatility regimes.

Every computed fifth-percentile Sharpe was negative. SPY narrowly exceeded its
baseline Sharpe (0.985 versus 0.956) with lower drawdown, but still failed stress.
TLT failed minimum trades. QQQ and IWM also failed the two-positive-fold and
baseline-Sharpe gates. GLD failed the -15% research drawdown gate and baseline
Sharpe comparison. All five failed at least one required gate. None is promoted.

## Locked-parameter sensitivity

The holding policy and selected fast are unchanged for these diagnostics.
The extra-bar column delays the whole signal one additional close-to-close
return. It is not a next-open executable fill simulation or an alternative
chosen after observing OOS results.

| ETF | 8 bps return | 16 bps return | 32 bps return | Extra-bar delay, 8 bps |
| --- | ---: | ---: | ---: | ---: |
| SPY | 15.96% | 15.13% | 13.49% | 14.23% |
| QQQ | 1.69% | 0.47% | -1.92% | 8.81% |
| IWM | 3.32% | 2.16% | -0.11% | 9.58% |
| TLT | 1.84% | 1.27% | 0.14% | 4.25% |
| GLD | 18.16% | 17.22% | 15.34% | 25.43% |

Positive point estimates are insufficient when the stress or independent-trade
gate fails. Do not change thresholds to repair these holdout outcomes.

## Tests and controls

Unchanged-main baseline actually ran: `62 passed in 2.19s`. Final implementation
suite: `87 passed`, from `engine/`:

```
PYTHONPATH=. python -m pytest -q
```

New tests cover a scalar independent window/state oracle for all three fast
values, non-overlapping window lengths, exact entry/exit thresholds, state
retention in the neutral band, 126-return warmup, prefix causality, price-scale
and return-sign invariance, next-bar accounting, transition costs, degenerate
references, invalid inputs, immutable dates, bounded pools, as-of lookup,
training-prefix calls, complete trial invariance after holdout perturbations,
chronological OOS boundaries, sparse bootstrap suppression and forward-only
observations in isolated SQLite. Existing paper-risk tests remain enabled.

Two existing integration tests now derive the latest eligible dated entry rather
than assuming October 16 will remain latest on a future date. The old October 16
entry remains exactly unchanged. No pending PR or earlier report is rewritten.

Preserved without modification: the first-55% selection limit, chronological
holdout, minimum-entry/fold activity rules, 10,000-finalist requirement when
eligible, 60 independently observed forward sessions, $1,000 hard paper cap,
8% new-risk pause, 10% drawdown exit, cash/per-position/gross limits, dual explicit
paper opt-ins and permanent prohibition of live-money trading. No actual paper
cycle or production storage write was invoked. The new family has no verified
forward sessions from this run. Test observations are synthetic mechanics only.

No pipeline, learning thresholds, order controller, database schema, dependency
manifest, CI workflow, frontend, hosting, worker, schedule, environment value or
secret was changed. No merge or production deployment occurred.

## Reproduction and remaining limitations

Exact trials, folds, boundaries, gates, metrics, stress and sensitivity are saved
in [2026-10-18-variance-timing-validation.json](2026-10-18-variance-timing-validation.json).
Reproduce from the same real Alpaca connector JSON export, from `engine/`:

```
PYTHONPATH=. python scripts/validate_variance_timing.py /path/to/export.json
```

Input SHA-256:
`d2023d20e622471a13ffa2be4b8bb893785e9b762c6401232f7362887bd78073`.
The raw export is not committed. A later retrieval may have revised prices or
different JSON serialization; exact reproduction needs the original export.
The script performs no network, broker or production database operation and
rejects bars later than the last closed session for this dated test.

The primary close-to-close backtest assumes an exact post-signal closing fill
that is not actually available after observing that close. The additional-bar
diagnostic does not cure all execution limitations. The shadow gate also uses
a more conservative existing 8-bps-per-held-session cost convention, rather
than this backtest's per-transition cost. Both conventions remain unchanged.

Hysteresis starts in cash at the first supplied history. A rolling feed can
discard a much older threshold crossing, making state initialization sensitive
to the history start if the ratio stays in its neutral band. Prefix causality
does not prove invariance to truncating the left edge. Persistent state or an
explicit boundary policy needs separate review before any paper deployment;
this report does not claim that operational issue is solved.

Repeated family development, overlapping history, model search and existing
cross-symbol production ranking create selection bias. The recent/reference
ratio is not a calibrated crash probability, risk forecast or proof of a positive
ETF risk premium. The fixed 252-period annualization is only suitable for the
daily results here, not the current hourly outputs. Historical OOS reuse is not
an untouched experiment, and no durable or deployable edge is established.

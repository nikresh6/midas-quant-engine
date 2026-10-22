# Seasoned closing-high hypothesis, October 22, 2026

## Frozen specification, before evaluation

Base: `14c267627d6bfee361a2fb0a43852be1289dc48e` in `nikresh6/midas-quant-engine`.
Reviewed core, registry, pipeline, learning, tests and PRs 1 through 13. Pending
shock-reversal, variance-timing, month-opening, gradual-momentum and
volatility-managed-trend proposals are not imported or rewritten.

Hypothesis: remaining near a previously established high may capture delayed
price adjustment after an initial rally, without buying the new-high event.
This is a conjecture about price paths, not observed investor behavior.

At each completed close, take the maximum of the trailing 252 closes including
today. Use the most recent occurrence if tied. Hold long for the NEXT return
only if that high is at least 20 bars old and price is within d percent of it.
Otherwise hold cash. The three fixed candidates are d=2, 5 and 10. In the
existing parameter schema, fast means distance percent, slow means 252 closes.
Flat histories, fresh highs and tied retests stay cash. No state carries beyond
the 252-close window; no positions before 252 observations. No shorts or leverage.

Primary evaluation is daily ETF bars. The registry can also explore the same
252-BAR rule on hourly prices; that is explicitly not a 52-week experiment and
does not add daily forward evidence. Daily and hourly remain separate.

## Evidence and falsification

- George and Hwang, Journal of Finance, October 2004,
  [The 52-Week High and Momentum Investing](https://www.bauer.uh.edu/tgeorge/papers/gh4-paper.pdf),
  studies nearness to annual highs in stock momentum portfolios. It motivates
  testing high proximity, not this fixed-distance, long/cash ETF strategy.
- Bhootra and Hur, Journal of Banking & Finance, 2013,
  [The timing of 52-week high price and momentum](https://www.sciencedirect.com/science/article/abs/pii/S0378426613002446),
  reports stronger performance for recent rather than distant highs. This is
  contrary evidence against indiscriminately favoring old peaks. The 20-bar
  exclusion is an unproven conjecture, not a result supported by that paper.

Prespecified falsification: select d using only the first 55% and the unchanged
cost/timing training objective. Report all five ETFs, no OOS asset selection.
Compare the selected rule with (a) identical proximity without the age filter,
(b) positive 251-return momentum and (c) buy-and-hold. Use paired 10-bar bootstrap
intervals for mean excess returns, 10,000 resamples per comparison. An age filter
without a positive lower 5% excess bound over its ablation has no demonstrated
incremental edge. These intervals do not correct all prior hypothesis searches.
Run the existing 10,000-path absolute-return stress only where activity allows.
Report 8/16/32 bps transition costs, an extra bar of delay, and next-open timing.
Do not retune on the holdout. Existing gates remain necessary, not sufficient.

## Validation

**Rejected. No ETF qualifies and no incremental edge is demonstrated.** The
specification above was not retuned after looking at the results.

Actual input: 954 completed daily Alpaca IEX bars per ETF, January 3, 2023 through
October 21, 2026. The October 21 session was newly retrieved on October 22; older
observations came from prior actual exports. Exactly five new bars were added
relative to the previous report. Source requests and SHA-256 hashes are in the
[machine-readable results](2026-10-22-seasoned-peak-validation.json). The
normalized combined-bar SHA-256 is
`e3ccb770dac8d230d93511447316170c0d34848fdca3913e41ffacfb7a78a93e`.

The first 524 prices, through February 4, 2025, select distance using the merged
`train_only_cost_timing_v2` objective. The 430 chronological holdout returns end
February 5, 2025 through October 21, 2026. All five are reported without using
holdout outcomes to choose an ETF. All 15 parameter trials are in the JSON.

| ETF | Distance | Robust training | OOS entries | OOS return | OOS drawdown | Stress Sharpe p05 |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| SPY | 5% | Pass | 7 | 7.44% | -5.02% | -0.771 |
| QQQ | 10% | Pass | 7 | 10.20% | -11.21% | -0.829 |
| IWM | 10% | Fail | 10 | -0.83% | -11.97% | -1.387 |
| TLT | 10% | Fail | 7 | -13.32% | -14.35% | -2.385 |
| GLD | 10% | Pass | 4 | 10.40% | -9.29% | Not computed |

Actually executed 10,000 absolute-return moving-block scenarios for each of
SPY, QQQ, IWM and TLT, 40,000 total. GLD has only four entries and correctly
skips absolute stress. IWM/TLT stress is diagnostic despite failed training.
All five fail baseline-Sharpe comparison; none passes full research gates.

The no-age control returned 17.32%, 22.04%, 6.50%, -13.32% and 58.70% for
SPY/QQQ/IWM/TLT/GLD respectively. The age exclusion reduced realized return on
four ETFs and made no difference for TLT. This is not a proof that the control
is tradable. There is no strictly positive lower 5% mean-excess bound against
ANY of the three controls for any ETF. Actually executed 150,000 paired block
resamples, 10,000 for each ETF/control. Sparse-event paired diagnostics do not
waive the absolute-stress activity gate, particularly for GLD.

| ETF | 8 bps | 16 bps | 32 bps | Extra-bar delay | Next-open proxy |
| --- | ---: | ---: | ---: | ---: | ---: |
| SPY | 7.44% | 6.24% | 3.88% | 8.21% | 8.89% |
| QQQ | 10.20% | 8.88% | 6.29% | 11.74% | 11.79% |
| IWM | -0.83% | -2.40% | -5.49% | 11.75% | 5.31% |
| TLT | -13.32% | -14.29% | -16.20% | -15.58% | -15.08% |
| GLD | 10.40% | 9.70% | 8.31% | 3.67% | 2.90% |

Execution timing materially changes IWM and GLD. Next-open uses close t's signal
for open t+1 to open t+2, with one fewer ending interval because the next open is
unobserved. It is a separate sensitivity check, not a newly selected strategy.

## Limits and preserved controls

This reused holdout is not an untouched program-wide test set. Repeated daily
hypothesis searches and correlated ETF returns create selection risk; bootstrap
intervals are conditional on this sample and are not corrected for all earlier
research attempts. Ten-bar blocks do not capture every long market regime.
Five ETFs and fewer than four years do not establish broad generalization.

Connector corporate-action adjustment is unspecified and unverified. IEX
closes/opens are feed-specific observations, not guaranteed executable fills.
Transition costs are a sensitivity model, not a full spread/impact model.
Uninvested cash earns zero in these research streams. Baseline metrics in the
unchanged pipeline spread an 8-bps cost across the holdout; the separate
full-path buy-and-hold control pays its initial entry cost before the holdout.
Neither figure is paper-account profit or a $1,000 sleeve return.

First-55% training, chronological OOS, 10,000 finalist stress, 60 independently
observed forward sessions, $1,000 capped paper sleeve, both opt-in flags,
8%/10% drawdown rules, no shorts/margin and permanent live-money prohibition
are unchanged. No orders, production writes or forward observations were
created by this validation. Pipeline, learning objective, storage, paper
controller, schedules, hosting, secrets and UI are untouched.

**Not yet deployed.** Research records a failed hypothesis, not a promotion.
Other pending dated PRs need append-only reconciliation if accepted later.

## Executed tests

Unchanged main: 86 passed. Final engine suite: 113 passed, one existing
Starlette/httpx deprecation warning. New tests cover an independent scalar
oracle, exact age/distance boundaries, most-recent tie handling, warmup,
bounded lookback, prefix/scale invariance, fresh-high distinction, invalid
inputs, next-return costs, holdout isolation, immutable registry, pool bounds,
sparse-stress suppression and independent forward observation behavior.

Command from repository root:
`PYTHONPATH=engine python -m pytest engine/tests -q`.
Reproduce the data check with a real connector JSON export containing all
timestamps, opens and closes:
`PYTHONPATH=engine python engine/scripts/validate_seasoned_peak.py INPUT OUTPUT`.
Raw provider data is not committed. The exact reviewed export hash is retained;
provider revisions can prevent byte-identical reconstruction.

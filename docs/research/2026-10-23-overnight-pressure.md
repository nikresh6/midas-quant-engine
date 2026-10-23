# Overnight reversal pressure, October 23, 2026

## Frozen hypothesis before evaluation

Repository: nikresh6/midas-quant-engine, ID 1421413475. Base main:
`14c267627d6bfee361a2fb0a43852be1289dc48e`. Reviewed current core, research,
learning, pipeline, storage, tests and strategy PRs through #14. No unmerged
research family is imported or replaced.

For each completed daily session i, count +1 when open[i] > close[i-1] and
close[i] < open[i]. Count -1 for the opposite pattern: open[i] < close[i-1]
and close[i] > open[i]. All other sessions, including ties, count zero.
Sum the last 20 completed-session counts. Long for the following return if
that net count is at least k; otherwise cash. Fixed candidate thresholds
k = 3, 5, 7, each over 20 sessions. In the existing schema fast is count
threshold and slow is session window. Twenty-one closes and aligned opens
are needed for the first signal. No current/future open is inferred from close.

Hypothesis: repeated overnight upward pressure followed by daytime selling
may indicate overcorrection and subsequent positive returns. This is a price
pattern proxy, not measured flows or identified investor types. Adding the
opposite-pattern subtraction is our unproven adaptation, fixed before results.

Sources accessed October 23, 2026:

- Akbas, Boehmer, Jiang and Koch (2022), Journal of Financial Economics 145,
  850-875, [Overnight returns, daytime reversals, and future stock returns](https://ink.library.smu.edu.sg/lkcsb_research/7712).
  The authors report a stock cross-sectional relationship between the frequency
  of positive overnight/negative daytime events and future returns. This is
  not evidence for ETF time-series timing with our thresholds.
- Lou, Polk and Skouras (2019), JFE 134, 192-213,
  [A tug of war: Overnight versus intraday expected returns](https://personal.lse.ac.uk/polk/research/TugOfWar.pdf).
  Their return decomposition motivates examining opens separately from closes;
  it does not establish this rule's profitability or feasible execution.

Daily-only. Hourly bars cannot be relabeled overnight sessions. Missing,
nonpositive or unaligned opens must fail closed. Daily provider timestamps
must establish distinct, ordered New York session dates. Short gaps may be
holidays; this input does not independently certify complete exchange coverage.

## Prespecified validation

Three candidates only. Select with the existing cost/timing objective on the
first 55% of prices and opens. Report all five ETFs chronologically OOS. No
parameter retuning or asset selection using the holdout.

Controls use the selected threshold: raw positive-overnight/negative-daytime
event count without subtracting opposite events, close-only negative-day
count, and buy-and-hold. Compare date-paired mean excess returns with 10,000
ten-bar block resamples each. Require a positive 5th-percentile excess bound
versus both event controls to claim incremental evidence. These diagnostics
do not replace any existing gate or correct the entire research search history.

Run 10,000 existing absolute-return bootstrap paths for each activity-eligible
candidate. Report 8/16/32-bps transition costs, one extra bar of delay and a
next-open-to-next-open proxy. Research accounting remains close-to-close; this
is not a strategy that collects only the overnight return or an actual fill model.

## Results

**Rejected. Zero ETFs qualify.** No parameters or thresholds were changed after
evaluation. All five fail the existing robust-training gate and positive
stressed-Sharpe gate. The rest of this section records the actual results.

Input: 955 completed daily Alpaca IEX bars per ETF, January 3, 2023 through
October 22, 2026. The October 22 session was newly retrieved on October 23;
earlier bars came from actual cached connector exports. This adds five new
bars total and zero independently observed forward outcomes.

The first 525 prices/opens, through February 5, 2025, were used for selection.
The chronological holdout has 430 returns ending February 6, 2025 through
October 22, 2026. Both opens and closes are sliced to the training prefix
before any selection calculations. The existing training objective and all
eight qualification gates are unchanged.

| ETF | Net count threshold | OOS entries | Net OOS return | OOS drawdown | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: | ---: |
| SPY | 3 | 18 | 14.21% | -5.71% | -0.135 |
| QQQ | 3 | 23 | -0.55% | -11.21% | -1.141 |
| IWM | 5 | 14 | 9.04% | -8.35% | -0.630 |
| TLT | 3 | 15 | -11.58% | -11.58% | -3.592 |
| GLD | 3 | 16 | 9.05% | -18.98% | -0.793 |

Actually ran 10,000 absolute moving-block bootstrap paths per ETF, 50,000 total.
All five have sufficient OOS activity; their stress results are diagnostic
because none passed robust training. SPY and IWM beat the existing baseline's
point-estimate Sharpe but that does not overcome their failed gates. GLD also
breaches the historical research drawdown gate.

Actually ran 150,000 paired control resamples, 10,000 per ETF/control. No mean
excess-return lower 5% bound is positive against any control. Removing the
opposite-event subtraction gives OOS returns of 28.18%, 37.72%, 8.45%, -7.05%
and 20.35% for SPY/QQQ/IWM/TLT/GLD. IWM's slight point-estimate improvement does
not establish incremental evidence. The close-only negative-day control is
almost always invested at these thresholds and is identical to buy-and-hold
in four holdouts; it is a deliberately simple control, not a fitted competitor.

| ETF | 8 bps | 16 bps | 32 bps | Extra-bar delay | Next-open proxy |
| --- | ---: | ---: | ---: | ---: | ---: |
| SPY | 14.21% | 10.97% | 4.76% | 5.61% | 9.14% |
| QQQ | -0.55% | -4.23% | -11.18% | 4.64% | -1.78% |
| IWM | 9.04% | 6.71% | 2.19% | 5.02% | 5.24% |
| TLT | -11.58% | -13.68% | -17.74% | -5.59% | -7.70% |
| GLD | 9.05% | 6.29% | 0.96% | 19.99% | 13.31% |

Costs and execution timing matter substantially. The next-open diagnostic
uses close t's completed signal for open t+1 to open t+2, with one fewer ending
interval because the final next open is unavailable. It does not authorize a
different timing strategy after seeing its result.

Full 15 parameter trials, folds, gates, sensitivities and provenance are in
[the validation JSON](2026-10-23-overnight-pressure-validation.json).
Normalized bars SHA-256:
`44eb5f6254b8a1f8d0f5ad5a94d2e847d00fdb24a34b91fe9b6934a1375db38e`.

## Integration and executed tests

The new family requires aligned observed daily opens through signal, backtest,
training/split helpers, optimizer, pipeline and forward observation. Hourly
cycles exclude it, and direct hourly evaluation rejects it. Missing opens
reject the affected daily evaluation and new shadow recording; legacy
close-only pools still operate without opens. Catchup can resolve a previously
saved signal without creating new signals. Price fingerprints include opens
whenever a pool consumes them, so revised opens cannot lend stale stress
evidence to a new experiment or overwrite the previous version.

Unchanged main: **86 tests passed**. Final engine suite: **119 tests passed**,
one existing Starlette/httpx deprecation warning. New tests cover scalar oracle
agreement; exact counts, ties and warmup; price-scale and prefix invariance;
bounded lookback; different opens with identical closes; absent/invalid inputs;
8/16/32-bps next-return accounting; open/close training isolation; daily date
validation; per-trial OOS diagnostics; hourly exclusion; revised-open history
isolation; immutable registration; and forward-only catchup in isolated SQLite.
The existing authenticated overview fixture now supplies synthetic opens so it
can exercise every registered family. No generated test prices enter the
historical validation report.

Executed command: `PYTHONPATH=engine python -m pytest engine/tests -q`.
Offline reproduction with actual connector input:
`PYTHONPATH=engine python engine/scripts/validate_overnight_pressure.py INPUT OUTPUT`.
No raw provider history is committed; hashes identify the exact reviewed export.
Provider revisions can prevent byte-identical reconstruction.

## Limits and release status

This is an ETF time-series adaptation of stock cross-sectional findings, with
raw signed event counts rather than the papers' full abnormal-frequency
construction. IEX opening/closing observations are not necessarily primary
exchange auction prices. Adjustment status is unspecified by the connector;
corporate actions and feed coverage can distort overnight gaps. Missing sessions
are not imputed or independently certified against the complete exchange
calendar. Valid timestamps alone do not establish point-in-time feed quality.

The holdout overlaps earlier research and is not an untouched program-wide
test set. Ten-bar bootstrap intervals are conditional on the observed sample,
do not cover all market regimes and do not correct all prior hypotheses.
Cash earns zero; spread, impact and taxes are not fully modeled. Close-to-close
and next-open simulations are not attainable-fill evidence. The pipeline
baseline spreads 8 bps across holdout returns, while the separate full-path
buy-and-hold control pays its entry cost before the holdout. Neither is paper
account profit or a $1,000 sleeve return.

No strategy promotion, broker orders, production storage writes or new forward
sessions. First-55% training, chronological OOS, 10,000 finalist stress, 60
independently observed forward sessions, the $1,000 paper cap, both opt-in
flags, 8%/10% drawdown controls, no shorts/margin and permanent live-money
prohibition remain. No hosting, schedules, secrets, dependencies or UI changes.

**Not yet deployed.** This draft records a failed hypothesis for review.
Reconcile other pending dated entries append-only if multiple PRs are accepted.

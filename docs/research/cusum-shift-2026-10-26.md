# Sequential directional shift research, October 26, 2026

Decision: reject promotion. This is a draft research record and is not yet deployed. All five candidates failed qualification. An additional state-replay integration requirement blocks operational use.

## Hypothesis and source

Repeated moderate directional returns may identify a changing regime more reliably than a moving-average crossing or a single shock. The hypothesis uses two cumulative evidence counters to enter long or exit to cash. It differs from the existing variance-ratio statistic and the open band-memory proposal: thresholds act on accumulated standardized returns, not the distance of price from a mean. This is new to the repository, not a claim of academic novelty.

NIST/SEMATECH describes two-sided tabular CUSUM for detecting process mean shifts, with nonnegative upward and downward sums and a reference allowance k. Source accessed October 26, 2026:
https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc323.htm

This is methodological evidence, not evidence of a profitable trading edge. Financial returns violate stable-process assumptions. The adaptation uses a rolling variance estimate and clipped observations, so standard CUSUM false-alarm probabilities do not apply. No statistical significance or probability-of-profit claim is made.

## Frozen specification

At each completed close t, estimate sample volatility from the 59 log returns in the preceding 60 closes, excluding the current return. Standardize the current log return against zero using that volatility and clip it to [-3,3]. Update upper=max(0,upper+z-0.5) and lower=max(0,lower-z-0.5). When upper strictly exceeds h, enter long and reset both counters. When lower strictly exceeds h, exit to cash and reset both counters. Otherwise retain the position. Start in cash with zero counters. Degenerate volatility at or below 1e-12 resets both counters and position to cash.

Only h varies, with predeclared values 3, 4 and 5; fast stores h and slow stores 60. A single observation from a reset state contributes at most 2.5, so cannot cross these thresholds. Existing next-return accounting and 8 bps turnover costs apply. This is a close-to-close approximation, not executable-fill evidence. Existing delayed-execution and higher-cost training checks remain active.

The first 55% selects h. The chronological final 45% is reporting-only, with no retuning after viewing results. The comparator is an unbuffered close-above-60-close-mean rule at equal costs. Repeated use of these historical dates across the research program prevents treating this as an untouched program-level holdout.

## Actual diagnostic results

Reused actual Alpaca SIP connector bars: 2,718 closes per ETF, January 4, 2016 through October 23, 2026. No new bars were acquired during this premarket run. Training uses 1,494 closes; 1,224 holdout returns begin December 8, 2021. The adjacent JSON records normalized input hashes and complete diagnostics.

Price adjustment is not exposed by the connector and remains unverified. The local runner does not assert production's adjustment=all provenance. Results are diagnostic price-path returns, not qualified adjusted investment performance. No SQL records, orders or forward observations were generated.

| ETF | h | Holdout return | Drawdown | Entries | Finalist bootstrap paths | Overall gates |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| SPY | 3 | 19.34% | -22.17% | 7 | 10,000 | Failed |
| QQQ | 4 | 2.58% | -12.91% | 1 | 0 | Failed |
| IWM | 3 | 17.43% | -24.56% | 5 | 10,000 | Failed |
| TLT | 3 | -31.22% | -31.28% | 4 | 0 | Failed |
| GLD | 3 | 100.43% | -13.94% | 6 | 10,000 | Failed |

All five failed robust training. SPY also lacked sufficient training validation activity and uses a diagnostic fallback threshold. QQQ and TLT correctly skipped finalist stress because fewer than five holdout entries were observed. GLD passed the other reported research gates but must not be promoted over its training failure. Large cumulative returns alone do not establish an edge.

The separate paired comparison uses 10,000 ten-session block-resampled paths per ETF, seed 20261026, and reports the 5th/95th percentiles of annualized arithmetic mean excess return against the unbuffered control. These are reporting diagnostics, not an override of sparse-trade or other qualification gates. Bootstrap paths and overlapping historical checks do not create independent forward sessions. Cash yield is zero in the existing model.

## State integration limitation

CUSUM is path dependent. Prefix replay produces the same historical signals, but truncating the start of the history can change the accumulated state. The existing forward scorer uses a bounded history request, whereas daily historical research uses the full history. Operational use requires a versioned checkpoint or identical replay origin, plus tests of restart and forward/backtest consistency. This PR deliberately leaves execution and forward infrastructure unchanged and must remain draft until that integration is resolved. Passing pure signal tests does not establish production readiness.

## Implementation and validation

Only core.py, the immutable October 26 registry entry, family tests, a diagnostic runner and this report are changed. Prior main registry dates are preserved. Other unmerged research families are not silently included.

Backend test command, from engine: `../.venv/bin/python -m pytest -q`.

The suite passed 115 tests. Initial synthetic tests incorrectly assumed a random path must trigger every threshold and that a large shock followed by small returns must trigger entry despite the shock raising estimated volatility. Those fixtures were corrected to test isolated clipping and a separate sustained shift; the signal algorithm was not tuned to make them pass. Tests independently reconstruct the scalar recurrence and verify scaling, warmup, transitions, degenerate variance, prefix causality, training-only selection, next-bar costs, configuration guards and immutable dates.

Diagnostic command from repository root: `PYTHONPATH=engine .venv/bin/python engine/scripts/validate_cusum_shift.py INPUT_DIR OUTPUT_JSON`. INPUT_DIR contains the retrieved sip-{SYMBOL}.json files and latest-sip.json. Raw provider data is not committed. Report hashes identify inputs; later retrieval may include provider revisions. The runner writes only its output report. The local test environment installed httpx2 for Starlette TestClient; product dependencies were not changed.

All first-55%-only selection, chronological OOS, 10,000 finalist simulations, 60 independently observed forward sessions, $1,000 paper sleeve, two paper opt-in flags, 8%/10% operational drawdown rules, no-short/no-margin rules and permanent live-money prohibition remain unchanged. No promotion, order enablement, merge, deployment or hosting change was performed.

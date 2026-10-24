# Downside balance hypothesis, October 24, 2026

Decision: reject promotion on the observed diagnostic evidence. Keep this proposal as a draft research record, not a trading recommendation. Not yet deployed.

## Hypothesis and prior work

A rising ETF may have more resilient subsequent returns when negative daily returns contribute less of its recent squared variation. This is a new direction-asymmetry filter, distinct from total-volatility sizing, return-sign counts, variance-ratio persistence, seasonal entry or overnight-pressure ideas already reviewed in repository history.

Source: Barndorff-Nielsen, Kinnebrock and Shephard, *Measuring downside risk, realised semivariance*, August 20, 2008:
https://shephard.scholars.harvard.edu/sites/g/files/omnuum7741/files/downside200808.pdf

The paper motivates separating negative and positive variation using high-frequency returns. It does not establish profitable ETF timing with daily closes. This daily-close adaptation and its thresholds are hypotheses, not replications or demonstrated alpha.

## Frozen specification

For the latest 126 completed closes (125 log returns), divide the sum of squared negative log returns by the sum of all squared log returns. Hold long only when that share is strictly below 35%, 40% or 45% and the latest close exceeds the first close in the window. Flat windows stay in cash. The `fast` field encodes percentage, not a moving-average length. Signals at close t affect only the following return. No volume, future prices, shorts or leverage are used.

The first 55% of prices selects among the three thresholds with the existing fold and historical-window cost/delay checks. The final 45% is chronological holdout. No threshold was retuned after inspecting it. Repeated windows and bootstrap draws are correlated diagnostics, not new data or forward sessions. These historical periods have also appeared in previous research; this is not an untouched program-level holdout.

## Actual diagnostic evaluation

Actual Alpaca SIP connector prices: 2,718 daily bars per ETF, January 4, 2016 through October 23, 2026. Cached history through October 22 was extended by one newly retrieved October 23 bar per ETF. Training uses 1,494 closes; holdout returns start December 8, 2021. Normalized input hashes and full results are in the adjacent JSON report.

The connector does not expose its adjustment setting. Price-adjustment consistency, distributions and corporate actions are not independently verified. These modeled results cannot qualify a strategy or be presented as adjusted investment returns. Production's explicit adjustment=all path was not exercised by this local evaluation.

| ETF | Selected threshold | Diagnostic holdout return | Entries | Finalist bootstrap draws | Passed gates |
| --- | ---: | ---: | ---: | ---: | --- |
| SPY | 45% | 10.83% | 24 | 10,000 | No |
| QQQ | 45% | 22.20% | 11 | 10,000 | No |
| IWM | 40% | -18.52% | 18 | 10,000 | No |
| TLT | 40% | 0.19% | 1 | 0 | No |
| GLD | 35% | 7.03% | 5 | 10,000 | No |

All training selections failed resilience or sufficient-activity checks. All four computed stress lower-tail Sharpes were negative. TLT's finalist stress was correctly skipped for insufficient trades. GLD's threshold is a diagnostic fallback because training activity was insufficient.

A separate paired 10,000-draw, 10-session block bootstrap compares each chosen strategy against the same 126-close positive-trend filter without the downside condition, using equal 8 bps turnover costs. This diagnostic uses annualized arithmetic mean excess returns, not compounded performance. TLT's positive interval reflects mostly avoiding a losing control with just one strategy entry; it does not establish a tradable edge. GLD's interval is wholly negative. The other three intervals span zero. Neither comparator nor bootstrap changes selection or qualification.

## Validation and reproducibility

Run from repository root with the engine dependencies, pytest and the installed Starlette TestClient dependency:

```
cd engine
../.venv/bin/python -m pytest -q
```

Actual outcome: 115 passed in 3.74 seconds. An initial run had 112 passes and three TestClient failures due to a missing local httpx2 package. Installing that test dependency resolved them; no product dependency files changed.

Tests cover warmup, flat and falling paths, independently calculated formula, price-scale invariance, nested thresholds, future-data perturbation, training-only selection, next-bar accounting, cost drag, configuration validation and immutable registry dates.

To repeat the diagnostic with the same provider-response schema:

```
PYTHONPATH=engine python engine/scripts/validate_downside_balance.py INPUT_DIR OUTPUT_JSON
```

INPUT_DIR contains sip-SPY.json, sip-QQQ.json, sip-IWM.json, sip-TLT.json, sip-GLD.json and latest-sip.json. Raw provider files are not committed. Hashes permit matching a supplied dataset, but fresh retrieval may include provider revisions. This script writes only its report and never engine state or orders.

The 60 independently observed forward sessions, 10,000 finalist stress requirement, paper-only opt-ins, $1,000 sleeve, drawdown rules and live-money prohibition are unchanged. No candidate was promoted, no execution was enabled and no hosting settings were changed.

# Stateful trend buffer, October 25, 2026

Decision: no promotion. All five diagnostic candidates failed qualification. This draft proposes a new research family, not an established profitable strategy. Not yet deployed.

## Hypothesis and evidence

A stateful no-trade band may reduce repeated entries and exits near a moving average enough to compensate for later trend entry and exit. This tests trading friction and position persistence, rather than changing the moving-average pair in the existing stateless trend template. It is distinct from previous open proposals concerning downside asymmetry, volatility scaling, isolated shocks, overnight pressure, gradual momentum, seasonality and the age of a price peak. It is new to this repository's reviewed research, not a claim of academic novelty.

Brock, Lakonishok and LeBaron (1992), *Simple Technical Trading Rules and the Stochastic Properties of Stock Returns*, studied moving-average and trading-range rules on historical Dow data with bootstrap comparisons. The author's institutional record was accessed October 25, 2026:
https://scholarworks.brandeis.edu/esploro/outputs/journalArticle/Simple-Technical-Trading-Rules-and-the/9924036588601921
DOI: https://doi.org/10.1111/j.1540-6261.1992.tb04681.x

That historical study motivates a falsifiable technical-rule experiment, not a claim that this ETF adaptation works after current costs. Full-text mirror retrieval failed; this proposal does not claim to replicate the paper's precise implementation. The stateful rule and fixed band widths below are our predeclared research specification.

## Frozen rule

Use the mean of the latest 126 completed closes. Start in cash. Enter long when the current close is strictly above the mean times (1 + band). Exit to cash strictly below the mean times (1 - band). Between the two boundaries, including equality, retain the prior position. Test bands of 1%, 2% and 3%; the `fast` parameter stores this integer percentage. No lookahead, shorting, leverage or volatility targeting is introduced. The existing backtest shifts signals once, with 8 bps per unit turnover; it remains a close-to-close execution approximation, not evidence of executable fills. Existing training delay and higher-cost scenarios remain enabled.

Only the first 55% chooses the band. The final 45% is diagnostic chronological holdout with no retuning. A fixed comparator holds when the close exceeds the same 126-close mean, with no buffer and the same cost model. The paired block bootstrap resamples excess returns against that comparator for reporting only. Existing finalist stress gates remain authoritative. Reused holdouts across this research program are not untouched new evidence, and overlapping checks are not independent trials.

## Actual results

Reused actual Alpaca SIP connector data, 2,718 daily bars per ETF from January 4, 2016 through October 23, 2026. No new bars were acquired on this Sunday. Training uses 1,494 closes, with 1,224 holdout returns starting December 8, 2021. Input hashes and complete metrics are in band-memory-2026-10-25.json. The connector's adjustment setting remains unverified; these results are diagnostic only and do not claim adjusted total returns. No engine state or forward observations were written.

| ETF | Band | Diagnostic return | Maximum drawdown | Entries | Turnover, buffer / control | Finalist draws |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SPY | 1% | 43.33% | -19.31% | 9 | 18 / 46 | 10,000 |
| QQQ | 1% | 64.01% | -16.24% | 9 | 19 / 37 | 10,000 |
| IWM | 1% | 7.75% | -24.42% | 12 | 24 / 64 | 10,000 |
| TLT | 2% | -31.29% | -31.31% | 7 | 15 / 53 | 10,000 |
| GLD | 3% | 116.02% | -23.03% | 3 | 7 / 32 | 0 |

Turnover counts unit changes in exposure, including exits, not round trips. Reduced turnover is observed for all five, but does not establish an economic edge. Every candidate failed the existing research drawdown gate and robust-training gate. SPY and QQQ lacked sufficient training validation activity, so their bands are diagnostic fallback references rather than supported selections. GLD lacked five holdout entries and correctly skipped finalist stress. QQQ's positive stress lower-tail Sharpe does not override its other failures. No candidate passed overall qualification.

The separate paired comparator test uses 10,000 resampled paths per ETF, 10-session blocks and seed 20261025, reporting the 5th/95th percentiles of annualized arithmetic mean excess return. It is not a second promotion test and does not rescue sparse-trade candidates. Cash yield is zero in the existing model. No simulation counts as an independently observed forward session.

## Implementation and validation

Changes are limited to the new core signal, immutable October 25 registry entry, unit tests, diagnostic runner and reports. Earlier main registry dates are intact. Unmerged research PRs, including October 24, are not silently imported into this branch.

Run backend tests from engine with `../.venv/bin/python -m pytest -q`. Run diagnostics from repository root with `PYTHONPATH=engine .venv/bin/python engine/scripts/validate_band_memory.py INPUT_DIR OUTPUT_JSON`. INPUT_DIR requires the previously retrieved sip-{SYMBOL}.json files and latest-sip.json, each with the provider's bars map. Raw provider responses are not committed. Input hashes identify the dataset; fresh provider downloads may contain revisions.

The full backend suite passed 116 tests. An initial equality fixture failed because its repeating-decimal inputs did not average to the exact intended boundary in floating point. Replacing it with exactly summing integer prices fixed the fixture; signal logic was unchanged. Tests cover both state retention directions, exact boundaries, warmup, monotonic/flat paths, independent scalar calculations, price scaling, prefix causality, training isolation, next-bar cost accounting, invalid parameters and immutable dated registration. The local test environment includes httpx2 for the installed Starlette TestClient. No product dependency files changed.

All 60-session forward requirements, finalist simulation requirements, $1,000 paper sleeve, two paper opt-in flags, 8%/10% operational drawdown rules and permanent live-money prohibition remain unchanged. No orders were enabled or sent, and no deployment or hosting change was made.

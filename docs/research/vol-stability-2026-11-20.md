# Volatility stability, 2026-11-20

Research timestamp: 2026-11-20T11:38:04.330245+00:00

Family vol_stability. Stable variant vol_stability:21:126. Original research-only hypothesis, no parent. All five ETFs fail qualification. No promotion or order activation.

## Verified source and testable adaptation

[Baltussen, van Bekkum and van der Grient, Unknown Unknowns: Uncertainty About Risk and Stock Returns](https://personal.eur.nl/vanbekkum/2018JFQA_unknown_unknowns.pdf), JFQA August 2018. Accessed November 20, 2026: abstract, introduction, measurement and data passages. The paper normalizes variation in implied volatility by its mean and studies subsequent stock returns.

An exact replication was rejected here because historical option-implied volatility data are unavailable in the verified research cache. Instead we predeclare a distinct, testable historical-price proxy: a low coefficient of variation across rolling realized-volatility estimates may favor subsequent long exposure. Realized volatility is not expected implied volatility; stock cross-sectional evidence does not establish ETF time-series timing. The 0.25 threshold and daily horizon are our unproven choices. No source return estimate is imported as a forecast.

## Frozen executable rule

Use 126 completed simple returns from 127 closes. Compute the sample standard deviation of each overlapping 21-return subwindow, producing 106 volatility estimates. Divide their population standard deviation by their mean. Enter or retain long if the ratio is strictly below 0.25. Otherwise cash, including warmup or mean volatility <=1e-12. Apply only to subsequent returns. Fast means volatility-estimator return count; slow means total return history. Daily bars tested, hourly use exploratory. Data requirement: ordered consistently adjusted positive closes for SPY, QQQ, IWM, TLT and GLD.

Potential favorable condition: persistent risk conditions. Failure conditions: stable declines, shocks after calm periods, lagging overlapping estimates, proxy mismatch and costs. The rule contains no positive-drift condition, position memory or inverse-volatility allocation.

Reviewed current main, all 22 registered families and dated hypotheses, 17 open PRs, November 18/19 reports and the live registry. PR 6 compares two variance levels with hysteresis; PR 13 sizes a trend by inverse volatility; main variance_compensation fits returns on variance; news_relief fits directional shock-to-risk effects. This candidate measures dispersion of a sequence of risk estimates. A test demonstrates different estimates after permuting returns while keeping total variance unchanged. Statistical distinctness does not establish independent alpha.

## Actual historical diagnostics

2,737 real Alpaca SIP daily bars per ETF, January 4, 2016 through November 19, 2026. One new completed session appended to cached prices; two overlapping closes per ETF match exactly. First 55% training, remaining chronological holdout is reused research evidence. Corporate-action adjustment remains unverified. No parameter changes after observing results.

| ETF | Holdout return | New entries | Drawdown | Buy/hold | Stress Sharpe p05 | Actual simulations |
|---|---:|---:|---:|---:|---:|---:|
| SPY | 13.98% | 6 | -23.14% | 52.94% | -0.566 | 10000 |
| QQQ | 39.02% | 4 | -28.38% | 63.61% | N/A | 0 |
| IWM | -26.59% | 3 | -41.01% | 19.85% | N/A | 0 |
| TLT | -46.37% | 0 | -48.53% | -46.41% | N/A | 0 |
| GLD | 68.00% | 5 | -21.70% | 98.65% | 0.135 | 10000 |

Holdout starts 2021-12-23 with 1232 returns. TLT carries exposure into the holdout despite zero NEW entries. Entry count is not the number of active sessions.

All five fail robust training and drawdown limits. GLD passes its lower-tail Sharpe check but cannot bypass those failures. SPY and GLD each received 10,000 finalist block-bootstrap paths, 20,000 total. QQQ, IWM and TLT correctly skip finalist stress for insufficient new holdout entries. These are resampled historical scenarios, not new independent observations.

| ETF | 16bps | 32bps | Extra bar delay | Relative low-vol level | Positive-return control |
|---|---:|---:|---:|---:|---:|
| SPY | 12.88% | 10.73% | 9.45% | 19.65% | 26.81% |
| QQQ | 38.13% | 36.36% | 35.62% | 48.71% | 50.88% |
| IWM | -27.00% | -27.81% | -26.33% | 2.55% | -11.78% |
| TLT | -46.37% | -46.37% | -46.37% | -42.14% | -35.34% |
| GLD | 66.66% | 64.01% | 60.71% | 33.01% | 90.27% |

Primary and controls incur 8bps per binary allocation change. Low-vol-level control enters when the latest 21-return sample volatility is below the 126-return sample volatility. Momentum control requires positive 126-bar price change. Buy/hold incurs 8bps entry. No cash interest, separate dividends or terminal liquidation; execution uses next-return close-based modeling, not verified broker fills. Historical windows, aligned SPY diagnostics, training folds and source hashes are in JSON.

No independent forward sessions were manufactured. No orders submitted. The 60-session gate, 10,000 finalist requirement, $1,000 paper cap, 20% ETF cap, cash-only/long-only funding, 8%/10% controls and both opt-in flags are unchanged.

## Provenance and existing adaptive challenger

The authenticated pre-release registry contains 36 code-defined variants plus max_cooling:18:126 accepted on November 19 as RESEARCH_ONLY. This run did not accept or promote that challenger. Its existing parent max_cooling:21:126, training-only comparison, source fields and exact 18/126 rule are preserved in engine/midas/provenance_records.json alongside the new variant. Earlier source access dates are retained; no claim of rereading its external source today.

provenance.py remains the executable metadata source. The version-controlled records file is a stable-ID audit registry, not a candidate loader or trading authorization. Tests ensure both records equal runtime metadata. New strategy provenance coverage 1/1 variant and 5/5 ETF identities; both newly recorded variant records are complete. Existing undocumented origins remain honestly labeled. The unchanged frontend adapter exposes runtime explanations and source links.

## Executed checks and release scope

22 new tests, including two durable provenance checks. Final full backend suite: 570 passed, one existing Starlette deprecation warning. External macro fetching was replaced with the offline fixture; external macro integration is not covered. Six frontend provenance adapter tests and 25 new-variant metadata assertions passed. No frontend changes or actual visual-browser validation claimed.

Tests include independent scalar variance arithmetic, temporal-order sensitivity, return scale/location/reflection invariance, constant and alternating paths, exact threshold/window boundaries, prefix causality, future mutation, finite-window replay, price scaling, next-return costs, invalid inputs, unchanged training under holdout mutations, registry and lineage.

Base main: 1ff7016fc4a6dbb704742fe0fff289009555b0dd. All 97 existing engine files matched current-main Git blobs before edits. Only core.py, research.py and provenance.py change; new tests, runner, provenance records and dated report/JSON are added. No migrations, schema, dependencies, UI, scheduler, database, order, flag or risk changes. Existing progress and adaptive code preserved.

Expected after verified deployment: 23 families, 37 code-defined variants, 38 total registered variants including the existing adaptive child, 190 ETF comparisons. A push or queued build does not establish deployment; verify backend commit and authenticated registry separately. No frontend build needed.

## Reproduction

PYTHONPATH=engine python engine/scripts/evaluate_vol_stability.py CACHE docs/research/vol-stability-2026-11-20.json

CACHE contains sip-SYMBOL.json Alpaca envelopes. Exact SHA-256 input digests are in JSON. Raw provider bars and credentials are not committed.

# L-skewness premium, 2026-11-19

Research timestamp: 2026-11-19T11:31:38.668310+00:00

Family lskew_premium. Stable variant lskew_premium:10:126. Original research-only hypothesis, no parent. All five ETFs fail qualification. No promotion or order activation.

## Verified sources and hypothesis

[Boyer, Mitton and Vorkink, Expected Idiosyncratic Skewness](https://scholarsarchive.byu.edu/facpub/8929/), 2010 journal issue, 2009 online. Author repository abstract accessed November 19, 2026. It reports a negative cross-sectional association between expected idiosyncratic stock skewness and returns, and explicitly warns that lagged skewness alone forecasts poorly. Full paper not claimed read.

[EnvStats lMoment method documentation](https://search.r-project.org/CRAN/refmans/EnvStats/html/lMoment.html), author Steven P. Millard, accessed November 19, 2026. Definitions and unbiased estimator formulas read, citing Hosking (1990). L-skewness is the third L-moment divided by the second.

Our adaptation asks whether negative total-return L-skewness identifies compensation for asymmetric risk in ETF time series. This is not expected idiosyncratic stock skewness or a replication of the paper. No source validates our threshold, horizon or ETF trading rule. Stable skewness pricing and recovery could favor it; persistent crashes, unstable distributions, weak forecasts, costs and the cross-sectional-to-time-series mismatch can defeat it.

## Frozen signal and distinctness

At each completed close use the preceding 126 simple returns, including the just-completed return. Estimate sample L-skewness using unbiased probability-weighted moments of sorted returns. Enter or retain long only below -0.10, otherwise cash. Warmup and constant windows are cash. Apply target to subsequent returns only. Fast=10 is threshold magnitude in hundredths, not a moving average; slow=126 is return count. Ordered consistently adjusted positive closes are the only data requirement. Daily bars were tested, hourly evaluations are exploratory.

Reviewed all 21 registered families, dated entries, 17 open PRs and November 17/18 reports. Unlike prospect_discount, this statistic is invariant to shifting return location, with no subjective gain/loss value or probability weighting. Unlike max_cooling, it uses full-distribution asymmetry rather than comparing recent maxima. Unlike downside_balance in PR 17, it does not partition squared returns around zero. No drift, last-loss, trend, or horizon-voting requirement. Statistical differentiation does not imply independent alpha. No unavailable external data substituted.

Complete durable family/variant provenance, exact arithmetic, parameter meanings, regimes and dynamic child lineage are recorded in engine/midas/provenance.py. The existing strategy detail adapter accepts exact-variant metadata and displays its documented source and explanation.

## Actual real-data diagnostics

2,736 Alpaca SIP closes per ETF from January 4, 2016 through November 18, 2026. One newly completed day appended to the cached real series; two overlapping closes per ETF match. First 55% training, chronological holdout starts December 22, 2021 with 1,232 returns. This holdout has been reused across research ideas and is retrospective diagnostic evidence, not untouched confirmation. No tuning after observing results.

| ETF | Holdout return | Entries | Drawdown | Buy/hold | Stress Sharpe p05 | Actual simulations |
|---|---:|---:|---:|---:|---:|---:|
| SPY | -2.96% | 5 | -9.78% | 57.57% | -1.3331152075030672 | 10000 |
| QQQ | -12.96% | 14 | -19.38% | 69.31% | -1.2295890932020956 | 10000 |
| IWM | 0.00% | 0 | 0.00% | 23.71% | N/A | 0 |
| TLT | 3.71% | 4 | -4.31% | -46.25% | N/A | 0 |
| GLD | 0.60% | 5 | -18.24% | 104.12% | -0.9062378819070142 | 10000 |

All fail robust training. SPY, QQQ and GLD each received 10,000 finalist dependent block-bootstrap paths, 30,000 total. All stressed lower Sharpe bounds are negative. IWM and TLT lack sufficient holdout entries and correctly received no bootstrap scenarios. Positive point estimates do not qualify TLT or GLD.

| ETF | 16bps | 32bps | Extra bar delay | Classical skew control | Negative-return control |
|---|---:|---:|---:|---:|---:|
| SPY | -3.74% | -5.28% | -0.33% | -13.33% | 14.21% |
| QQQ | -14.89% | -18.63% | -6.74% | -14.85% | 6.59% |
| IWM | 0.00% | 0.00% | 0.00% | 5.00% | 22.41% |
| TLT | 3.05% | 1.74% | 2.74% | -16.82% | -23.55% |
| GLD | -0.20% | -1.79% | 5.35% | 30.12% | 1.08% |

Primary strategy and controls incur 8bps per binary allocation change. Classical control uses the standardized third central moment below -0.10; equal numeric cutoffs are not equal-tail-probability or exposure-matched tests. Negative-return control buys when the 126-bar price change is negative. Baseline buys and holds with 8bps entry. Historical windows and aligned SPY comparisons are in the JSON. No separate dividend cash flows, cash interest or terminal liquidation; connector adjustment/corporate actions not independently verified. These are modeled returns, not broker fills.

No independent forward observations were created. No paper orders were submitted. Existing 60-session gate, 10,000 finalist requirement and all paper risk controls are preserved.

## Validation and release scope

22 focused tests passed. Full backend suite: 548 passed, one existing Starlette deprecation warning. The suite used the offline macro fixture and denied nonlocal network connections, so no external macro integration claim. Six existing frontend provenance adapter tests and 25 new-variant metadata assertions passed. No frontend changes or visual-browser validation claimed.

Tests cover independent pair/triple order-statistic oracle, location/scale/permutation invariance, reflection, degenerate windows, strict threshold, exact window boundaries, prefix causality, future mutation, finite-window replay, price scaling, next-return costs, invalid inputs, holdout-independent training, immutable registration and adaptive lineage.

Base main d487c5ca8a464362a40edfd5b7fe8b703d33a2bf includes the newer progress dashboard and adaptive registry digest changes. These are preserved. All existing engine files were compared with current-main Git blobs; only core.py, research.py and provenance.py are modified. New test, runner and dated evidence files are added. No migrations, schema, dependencies, trading flags, order code, risk limits or infrastructure changes.

Expected released registry: 22 distinct families, 36 variants, 180 ETF comparisons, up from 21/35/175. New provenance coverage: 1/1 variant, 5/5 ETF identities. Existing source omissions are not relabeled as verified. Backend release must be verified through health commit and authenticated runtime registry; a push alone is not deployment. No frontend build is needed.

## Reproduce

PYTHONPATH=engine python engine/scripts/evaluate_lskew_premium.py CACHE docs/research/lskew-premium-2026-11-19.json

CACHE contains sip-SYMBOL.json Alpaca envelopes. Exact input SHA-256 digests are in JSON. Vendor data and credentials are not committed.

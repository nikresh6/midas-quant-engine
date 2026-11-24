# Tail compensation, November 24, 2026

Research-only. All five ETFs fail qualification. No candidate promoted, no forward observations or broker fills generated.

## Identity and novelty

Verified nikresh6/midas-quant-engine, repository ID 1421413475, current main and running Render commit ebb79d516ad64851bc967f0366a16f95a1b8493b before changes. Existing local source hashes match main. Reviewed registered families, dated hypotheses, all 17 open PR mechanisms, recent research reports and authenticated registry. No schema/migration changes or trading controls changed.

Stable family tail_compensation, variant tail_compensation:10:126. Uses downside extreme-tail shape, not downside variance share (PR17), whole-distribution L-skewness, recent maximum cooling, volatility level/stability or positive drift. Positive returns do not enter the statistic. Rescaling all loss magnitudes preserves the estimate; changing the relative extremes changes it. This tests tail compensation separately from the existing skewness hypothesis. Fixed 10/126 and gamma>1/3 were specified before evaluation, with no result-dependent tuning.

## Verified provenance and rules

Original single-ETF adaptation inspired by Bryan Kelly and Hao Jiang, Tail Risk and Asset Prices, RFS 2014, published June 16, 2014. https://doi.org/10.1093/rfs/hhu039 . NBER working-paper abstract: https://www.nber.org/papers/w19375 . Accessed November 24, 2026 through retrieved publisher/NBER abstract text. Direct NBER page/PDF fetch returned 403, so no claim of full-paper reading. The source concerns common tail risk estimated from a stock cross-section, which is unavailable to this close-only single-ETF signal. This proxy does not replicate that measure or establish a transferable return premium.

Hill estimator definition checked in the official ReIns documentation: https://search.r-project.org/CRAN/refmans/ReIns/html/Hill.html , by Tom Reynkens based on Yuri Goegebeur code, referencing Bruce M. Hill (1975). No package code copied. The mean log-excess gamma is the reciprocal tail exponent under an appropriate Pareto-tail model. A small finite ETF sample does not prove that model or moment existence.

At each completed close calculate 126 log returns. Keep strictly negative returns as positive loss magnitudes and sort largest first. Require at least 11 losses. Gamma is the mean log magnitude of the largest 10 losses minus the log magnitude of loss rank 11. Enter or retain long only when gamma is strictly greater than 1/3. Otherwise exit to cash, including equality, tied-tail zero gamma, insufficient losses and warmup. Apply only to subsequent returns. No positive-drift filter.

Fast is count of extreme losses; slow is historical return-window length. Seed uses ten extremes relative to the eleventh loss across 126 returns. Threshold 1/3 is a predeclared research heuristic, not a calibrated significance level. Markets SPY, QQQ, IWM, TLT, GLD. Parent none. Needs ordered consistently adjusted positive closes and sufficient negative returns. Daily hypothesis; hourly runs exploratory. Favorable conditions: priced tail risk followed by compensation. Failure: continuing crashes, sparse extremes, threshold bias, non-Pareto loss distribution, timing and cross-section mismatch, transaction costs. Full structured provenance is version controlled in provenance_records.json and provided dynamically by provenance.py.

## Actual validation

665 backend tests passed in 14.14 seconds, one existing Starlette deprecation warning, using offline macro fixture. Nineteen added tests cover independent scalar formula, heavy/thin/sparse tails, ties/warmup, gain and order independence, strict threshold, future mutation and prefix replay, finite-window restart equivalence, scale invariance, first-55%-only training, next-return cost accounting, invalid inputs, stable registry and adaptive lineage. Six existing frontend provenance adapter tests passed; 25 new per-ETF metadata assertions passed. Existing frontend renders runtime source/rules, so no frontend deployment requested.

Real cached Alpaca SIP history plus freshly retrieved November 23 bars. 2,739 daily closes per ETF, January 4, 2016 to November 23, 2026. Two overlapping closes per ETF match exactly; adjustment/corporate-action consistency beyond that remains unverified. Source-cache SHA-256 hashes in JSON. No missing bars fabricated. First 55% training, reused chronological holdout December 27, 2021 through November 23, 2026, 1,233 returns. Appending data moved the automatic 55% boundary; not directly comparable to prior-day holdout totals. These are retrospective diagnostics, not untouched program-wide OOS or forward evidence.

50,000 actual dependent moving-block bootstrap scenarios, 10,000 per ETF, block size 10, seed 2026. Binary signal at 8bps per transition, 16/32bps cost checks, extra one-bar delay, passive and positive-endpoint/daily-median controls, historical regime windows recorded in JSON. Cash interest zero, no separate dividends or terminal liquidation, idealized close execution rather than broker fills.

| ETF | OOS total | Buy/hold | Drawdown | Entries | Stress p05 Sharpe | 16bps total | Extra delay total |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 21.42% | 53.36% | -19.00% | 15 | -0.398 | 18.53% | 21.10% |
| QQQ | 5.65% | 63.89% | -29.57% | 10 | -0.606 | 4.05% | 5.16% |
| IWM | -11.72% | 19.59% | -29.41% | 22 | -0.804 | -14.78% | -14.62% |
| TLT | -29.31% | -45.04% | -33.27% | 17 | -1.876 | -31.16% | -30.37% |
| GLD | 31.83% | 96.93% | -26.99% | 15 | -0.330 | 28.60% | 27.34% |

All five fail stressed Sharpe, drawdown, baseline Sharpe and robust training. No promotion. Independent 60-session requirement and all other paper flags/gates/limits remain unchanged.

Reproduce: PYTHONPATH=engine python engine/scripts/evaluate_tail_compensation.py CACHE docs/research/tail-compensation-2026-11-24.json . CACHE needs actual sip-SYMBOL.json provider envelopes, not generated data.

Pre-release authenticated registry: 26 families, 40 seeds plus one adaptive variant, 205 ETF comparisons; paper execution disabled. Staged addition is one family/variant, expected 27 families, 41 seeds, 42 variants and 210 ETF comparisons. Verify actual published/deployed revisions separately; a commit alone is not deployment.

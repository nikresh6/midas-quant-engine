# Median block drift, November 22, 2026

Research-only. All five ETFs fail qualification. No forward observations or broker fills were generated.

## Identity and novelty

Verified nikresh6/midas-quant-engine, repository 1421413475, based on main 6c740e215e803ac19efa9e687bbd27831ddde547. Reviewed all registered families, dated ideas, recent reports and all 17 open PR descriptions. No schema or migration change. Prior duplicate fip_continuity remains withdrawn; its audit evidence is preserved. The corrected bipower deployment was verified before this work.

New stable family median_block, variant median_block:9:126. This uses the median of disjoint block mean log returns, rather than day-sign participation (PR11), nested horizon votes (PR22), cumulative prospect utility, rank shifts or endpoint momentum. Tests give concrete disagreement with endpoint and daily-median controls. Fixed 9/126 declared before evaluation; no post-result tuning.

## Provenance and rules

Original ETF timing hypothesis adapted from Lugosi and Mendelson, Mean estimation and regression under heavy-tailed distributions, a survey. https://arxiv.org/abs/1906.04280 and https://arxiv.org/pdf/1906.04280, accessed November 22, 2026, abstract and section 2.1. Source explains median-of-means estimation, not a trading strategy. Independent identically distributed sample guarantees do not apply automatically to dependent ETF returns.

After 126 completed returns, retain the newest 9*floor(126/9) log returns, discard the oldest remainder, and divide chronologically into 9 equal nonoverlapping blocks. Compute each block arithmetic mean log return, then their median, averaging the two middle means for even block counts. Enter or retain long only if this median is strictly positive. Otherwise exit to cash, including zero and warmup. Apply target to subsequent returns only.

Fast means block count. Slow means return-window/warmup length. Seed is nine blocks of fourteen daily log returns. Equal-block truncation and averaged even median are explicit implementation adaptations. Positive robust drift might survive isolated shocks; failures include block alignment, regime changes, dependence, ignored rare gains and costs. Parent: none. Markets: SPY, QQQ, IWM, TLT, GLD. Needs ordered consistently adjusted closes. Full structured metadata is in engine/midas/provenance_records.json and runtime provenance.py, including dynamic parameter meanings and lineage.

## Validation

628 backend tests passed, one existing Starlette deprecation warning, using offline macro fixture. Includes 15 new tests for scalar oracle, odd/even and remainder rules, shock counterexamples, warmup, invalid inputs, prefix/future mutation, finite replay, scale invariance, subsequent-return costs, first-55%-only selection and registry/lineage. Six existing frontend provenance adapter tests and 25 new per-ETF metadata assertions passed. The first ad hoc assertion command used the wrong export name, then passed after correcting the test invocation; production frontend code was unchanged.

Cached real Alpaca SIP bars, 2,738 per ETF, January 4, 2016 through November 20, 2026. Reused chronological holdout December 23, 2021 through November 20, 2026, 1,233 returns. This is retrospective evidence, not untouched prospective OOS. Raw cache hashes are in the accompanying JSON. Adjustment/corporate action consistency remains unverified. No missing prices filled. Binary exposure, 8bps per position change, 16/32bps and extra one-bar execution delay checks, passive baseline and positive-return/daily-median controls. Zero interest on cash; no separately credited dividends or terminal liquidation. Daily close execution remains idealized. Historical windows are in JSON.

50,000 actual moving-block bootstrap scenarios, 10,000 per ETF, block size 10, seed 2026. Resampling adds zero independent forward sessions.

| ETF | OOS total | Buy/hold | OOS drawdown | Stress Sharpe p05 | 16bps total | Extra delay total |
|---|---:|---:|---:|---:|---:|---:|
| SPY | 48.92% | 47.38% | -16.54% | -0.160 | 30.50% | 7.99% |
| QQQ | 50.33% | 54.33% | -26.35% | -0.270 | 32.16% | 24.13% |
| IWM | -22.47% | 16.40% | -39.45% | -1.044 | -37.71% | -21.49% |
| TLT | -20.42% | -45.68% | -20.42% | -1.661 | -33.70% | -43.33% |
| GLD | 105.61% | 91.36% | -22.89% | 0.196 | 89.17% | 114.56% |

All fail drawdown. GLD passes stress but fails robust training; SPY/QQQ fail stress, active validation and robust training; IWM/TLT lose money and fail stress. No candidate promoted. Existing independent 60-session and other paper gates, flags and limits unchanged.

Reproduce: PYTHONPATH=engine python engine/scripts/evaluate_median_block.py CACHE docs/research/median-block-2026-11-22.json. The cache must contain actual Alpaca get_stock_bars envelopes sip-SYMBOL.json.

Pre-release live registry: 24 families, 38 seed variants plus one adaptive variant, 195 ETF comparisons. Staged addition: one family and one variant, giving 25 families, 39 seeds, 40 including adaptive and 200 ETF comparisons if the adaptive registry is unchanged. Deployment must be checked separately against actual running commit and authenticated registry. No frontend code changed or build requested.

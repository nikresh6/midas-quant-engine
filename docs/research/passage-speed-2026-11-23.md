# Passage speed, November 23, 2026

Research-only. Every ETF fails qualification. No paper promotion, forward observations or broker fills generated.

## Identity and novelty

Verified exact repository nikresh6/midas-quant-engine, ID 1421413475. Based on current main 6f5130631ccbf30f7d2da0bc51f4d03c77c2feaf, also verified on Render before changes. All present engine files match main blobs. Reviewed all 25 registered families, dated hypotheses, 17 open PR descriptions, recent reports and authenticated registry. Existing inactive/withdrawn records retained. No schema or migration changes.

New family passage_speed, variant passage_speed:2:126. First-passage waiting times across historical paths differ from endpoint momentum, extrema recency, current drawdown recovery (PR23), negative sign-spell hazard, disjoint block medians and nested horizon votes (PR22). A synthetic reversed-return path keeps the same terminal gain but reverses the new decision. Parameter pair 2/126 fixed before evaluation, not retuned after failure.

## Provenance

Original ETF timing hypothesis adapted from Jensen, Johansen and Simonsen, Inverse Statistics in Economics: The gain-loss asymmetry. ArXiv submitted November 2, 2002; journal reference Physica A 324, 338 (2003). Source https://arxiv.org/abs/cond-mat/0211039 and PDF https://arxiv.org/pdf/cond-mat/0211039 accessed November 23, 2026, abstract and first-passage definition. The paper describes waiting-time distributions and asymmetry; it does not establish this trading edge.

At each completed close take 127 closes. For every starting close with all ten subsequent closes inside that window, measure the first lag 1..10 whose cumulative log return reaches +2/100 and separately -2/100. Assign 11 to a threshold not reached within ten bars. Include every eligible start, including both censored outcomes. Enter or retain long only when the sum of gain times is strictly smaller than the sum of loss times. Otherwise exit to cash, including equality and warmup. Apply only to subsequent returns.

Fast is a log-return barrier in percentage points, not a moving average. Slow is the completed return history. Seed uses 117 fully observed ten-bar paths in 127 closes. No-hit paths count as 11, not omitted. This bounded score is not an estimate of unrestricted mean waiting time. Both barriers are evaluated independently. No wavelet detrending, future-start labels, high/low barrier fills, or hidden persistent state. Daily hypothesis; hourly evaluations are exploratory. Favorable regime: persistent directional pressure. Failure conditions: overlapping paths, regime shifts, censoring/horizon sensitivity, volatility-dependent barrier reachability and costs. Parent none. Markets SPY/QQQ/IWM/TLT/GLD; ordered consistently adjusted positive closes required. Metadata persists by stable ID in provenance_records.json and dynamic runtime metadata.

## Actual validation

646 backend tests passed in 14.36 seconds with one pre-existing Starlette deprecation warning, using offline macro fixture. Includes 18 new tests: independent scalar oracle, censor inclusion, mature labels, warmup, directional/flat cases, prefix/future mutation, finite-window replay, scale invariance, same-terminal-return counterexample, next-bar cost accounting, training-prefix independence, invalid inputs, registration and adaptive lineage. Initial synthetic counterexample fixture did not change the decision and failed; replaced with a verified fixed reversed-path example. Signal logic was not changed to fit that test. Six existing frontend provenance adapter tests passed; per-ETF metadata assertions also run. No frontend build requested.

Real cached Alpaca SIP data, 2,738 daily bars per ETF from January 4, 2016 through November 20, 2026. First 55% training. Reused chronological holdout December 23, 2021 through November 20, 2026, 1,233 returns. No new market sessions acquired or filled. Exact raw-cache hashes and full diagnostics in accompanying JSON. Corporate-action adjustment consistency remains unverified. Reused holdout is not untouched program-wide OOS.

Binary stream uses 8bps per transition; 16/32bps and an extra one-bar delay are evaluated. Buy-and-hold, endpoint-positive-return and daily-median controls are recorded. Cash earns zero interest; no separate dividend credit or terminal liquidation; close execution is idealized, not broker fills. Historical window diagnostics are included.

40,000 actual dependent moving-block bootstrap scenarios, 10,000 each SPY/QQQ/IWM/TLT, block length 10, seed 2026. GLD has only three holdout entries and correctly receives zero stress scenarios with missing quantiles. Resampling adds zero independent observations.

| ETF | OOS total | Buy/hold | Drawdown | Entries | Stress p05 Sharpe | 16bps total | Extra delay total |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 34.68% | 47.38% | -17.79% | 9 | -0.255 | 32.65% | 32.91% |
| QQQ | 13.52% | 54.33% | -31.09% | 11 | -0.608 | 11.45% | 18.71% |
| IWM | 5.11% | 16.40% | -21.77% | 16 | -0.645 | 2.46% | -5.39% |
| TLT | -27.46% | -45.68% | -27.46% | 7 | -2.084 | -28.33% | -26.42% |
| GLD | 98.05% | 91.36% | -24.46% | 3 | N/A | 97.10% | 98.46% |

All fail drawdown and robust training. SPY/QQQ/IWM/TLT fail stressed Sharpe; GLD lacks entries for stress. No candidate promoted. First-55%-only selection, 60 genuinely independent forward sessions and all paper limits and flags unchanged.

Reproduce: PYTHONPATH=engine python engine/scripts/evaluate_passage_speed.py CACHE docs/research/passage-speed-2026-11-23.json, using actual sip-SYMBOL.json provider envelopes.

Pre-release authenticated live registry: 25 families, 39 seeds plus one adaptive variant, 200 ETF comparisons, paper execution disabled. Expected staged addition: one family and one seed, totaling 26 families, 40 seeds, 41 variants and 205 ETF comparisons. Published and deployed revisions require separate verification. Existing runtime metadata adapter displays rules, parameter meanings and source without a frontend deployment.

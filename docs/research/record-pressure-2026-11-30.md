# Record pressure, November 30, 2026

Research-only. All five ETF candidates fail qualification. No promotion, paper flag change, orders, or independent forward observations generated.

Verified repository nikresh6/midas-quant-engine, ID 1421413475. Based on main e807607cacfe804c06d206d4350acbd721aae064, preserving the newer evidence-first research and prospective portfolio-control release. Reviewed registered families, dated ideas, 17 open PR mechanisms, recent reports and authenticated available results. No schema migration or frontend change required.

## Hypothesis and provenance

Stable family record_pressure, variant record_pressure:10:126. Original hypothesis adapted from Majumdar and Ziff, Universal Record Statistics of Random Walks and Levy Flights (2008): https://arxiv.org/abs/0806.0057 . Abstract and full PDF accessed November 30, 2026. The source defines strict records and describes substantial random-walk record-count fluctuations. It does not establish trading alpha. Our two-sided imbalance, rolling anchor, ETF timing rule and threshold are original unvalidated adaptations, not statistical significance tests.

Repeated upper frontier expansion might reflect sustained demand. Using the latest 127 completed closes, the first close anchors both running extrema without being counted. Each later close strictly above every preceding close counts one upward record; each strictly below counts one downward record. Ties count neither. Enter or retain long only if upward minus downward count is at least ten; otherwise exit to cash, including warmup. Reset the anchor at each rolling window. Apply only to subsequent returns. Fast is the inclusive imbalance threshold; slow is return-interval count (126, hence 127 closes). Daily bars; hourly interpretation exploratory. Markets SPY, QQQ, IWM, TLT, GLD; ordered consistently adjusted finite positive closes required. Parent none.

Unlike extrema_recency this counts all frontier advances rather than the age of final extrema. Unlike breakout it does not require a current record. Unlike PR11 sign continuity it does not count individual up/down bars; a unit-test pair preserves every bar direction and final price while changing the signal. Unlike passage_speed it does not estimate barrier waiting times. Failure cases: random imbalance, stale records, window-anchor changes, abrupt crashes, ties, turnover. One fixed seed and three controls declared before evaluation; no post-result tuning.

Full structured provenance is version controlled in engine/midas/provenance_records.json, keyed by the stable variant, and supplied dynamically by provenance.py, including lineage for adaptive variants. Source attribution is explicitly original hypothesis with verified statistical motivation.

## Actual evaluation

Cached actual Alpaca SIP bars acquired November 28, 2,742 daily closes per ETF, January 4, 2016 through November 27, 2026. No new bars or filled prices. Cache hashes are in the JSON. Adjustment and corporate-action vintage consistency remain unverified.

First 55% training only, chronological retrospective OOS December 29, 2021 through November 27, 2026. This holdout has been reused across many research ideas and is not untouched program-wide OOS or independent forward evidence. Executed 10,000 dependent moving-block bootstrap scenarios per ETF, 50,000 total, block size ten, seed 2026. These resample historical returns, not independent backtests or forward sessions.

8bps per position change, 16/32bps sensitivity, one extra bar execution delay, buy-and-hold and historical regime diagnostics. Controls: same-window signed-bar imbalance >=10, current strict 126-bar high, and positive 126-bar endpoint return. Cash interest zero, no separate dividends or terminal liquidation. Idealized close execution is not a broker fill.

| ETF | OOS total | Buy/hold | 16bps | Extra delay | Stress p05 Sharpe |
|---|---:|---:|---:|---:|---:|
| SPY | 7.83% | 52.61% | 4.18% | 7.92% | -0.561 |
| QQQ | -2.93% | 61.97% | -7.12% | -0.37% | -0.680 |
| IWM | -23.35% | 22.82% | -28.68% | -19.75% | -1.192 |
| TLT | -12.69% | -45.24% | -14.90% | -12.47% | -1.740 |
| GLD | 68.19% | 98.13% | 63.40% | 64.83% | -0.059 |

All five fail stress-positive and robust-training gates. Four fail baseline Sharpe and drawdown gates; TLT passes those two but loses money. No candidate qualifies. GLD's positive point estimate does not overcome failed stress and drawdown tests. All detailed gates, controls, training diagnostics and regime windows are retained in record-pressure-validation-2026-11-30.json.

## Validation and release accounting

738 passed, 1 warning in 16.60s Backend regression suite passed, including 20 new record-pressure checks.
Six frontend provenance adapter tests and 25 per-ETF metadata assertions passed. Tests cover scalar oracle, strict records and ties, inclusive threshold, direction-count distinction, prefix/future mutation, finite-window restart, scaling, first-55%-only optimization, next-bar costs, invalid inputs and stable/adaptive provenance. Offline unit tests use an explicit macro fixture, not live macro validation. No new browser visual validation claimed. Existing Strategies details use the exact-variant runtime provenance adapter. No frontend deployment needed.

Before: 29 families, 43 seeds, 44 registered variants, 220 ETF rows. Staged: one new family/seed, expected 30 families, 44 seeds, 45 registered variants, 225 rows. New structured provenance 1/1 variants and 5/5 ETF rows; expected rich mechanism coverage 120/225 versus 115/220 previously. Legacy gaps remain undocumented rather than invented. Actual deployed counts and commit require post-publication authenticated verification.

Reproduce: PYTHONPATH=engine python engine/scripts/evaluate_record_pressure.py CACHE docs/research/record-pressure-validation-2026-11-30.json . CACHE requires real sip-SYMBOL.json envelopes.

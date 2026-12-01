# Feedback asymmetry, December 1, 2026

Research-only. All five ETFs fail qualification. No promotion, paper flags, risk limits, orders or forward observations changed.

## Identity, novelty and exact rule

Verified nikresh6/midas-quant-engine, repository ID 1421413475. Main and authenticated Render runtime both b0b0bf13ba168e58b955f2e9b822b0afd3c7086b before changes. Local tracked files matched Git blob hashes. Reviewed all 30 registered families, dated hypotheses, 17 open PR mechanisms, latest reports and available authenticated evidence. Existing schema, training registry and provenance adapter support this addition without migrations or frontend changes.

Family feedback_asymmetry, stable variant feedback_asymmetry:15:126. Original hypothesis: a positive directional feedback difference may identify exposure less dominated by loss-driven volatility feedback. It is a conjecture, not a demonstrated economic mechanism or alpha claim.

At each completed close compute the latest 126 simple returns from 127 closes. Compute Pearson correlation of each return with the next squared return, then the reverse correlation of each squared return with the next signed return. Enter or retain long only when the first minus the second strictly exceeds 0.15. Otherwise exit to cash, including warmup and undefined correlations. Only fully observed adjacent pairs enter either correlation. Apply exposure to subsequent returns. No price-trend or latest-return-sign condition.

For r[0..125], F=Pearson(r[:-1],r[1:] squared), B=Pearson(r[1:],r[:-1] squared), long iff F-B>0.15. Each correlation centers its own paired samples. Return magnitudes are scaled by their common maximum before squaring to avoid overflow. Zero magnitude or centered-vector norm <=1e-12 means undefined and cash. Fast is the correlation-difference threshold in hundredths; slow is return count, giving 125 fully observed pairs. No smoothing or latest-sign filter. Daily completed bars; hourly interpretation exploratory. Markets SPY, QQQ, IWM, TLT, GLD, consistently adjusted positive closes required. Parent none.

Unlike news_relief, this does not forecast conditional variance from signed squared shocks or require positive drift. Unlike variance_compensation, it does not regress future returns on preceding rolling variance. Unlike bounce_relief and PR20, it is not linear return autocovariance/correlation. Reversing time swaps F/B and negates their difference while preserving the return distribution. Unlike threshold_response it does not forecast a next return from separate sign-conditioned slopes. The fixed threshold and sample size were declared before evaluation and were not retuned after results.

## Verified source and provenance

Original hypothesis adapted from Jean-Philippe Bouchaud, Andrew Matacz and Marc Potters, The leverage effect in financial markets: retarded volatility and market panic, arXiv v2 January 16, 2001, later PRL87,228701. Source: https://arxiv.org/abs/cond-mat/0101120 . Abstract and PDF accessed December 1, 2026, including the empirical return/squared-return correlation definition. The source studies directional return-volatility dependence. Our centered Pearson difference, lag-one sample, cutoff and ETF timing rule are unvalidated adaptations, not a replication or statistical significance test.

Favorable regime hypothesis: persistent positive asymmetry with favorable subsequent risk compensation. Failures: noisy third-order dependence, outlier domination, reverse-feedback contamination, structural breaks, crashes and costs. No causal economic inference follows from correlation alone. Durable source_type=original hypothesis, exact rules, parameter meanings, timeframe, regimes and lineage are in engine/midas/provenance_records.json and runtime provenance.py. No social-media source claimed.

## Actual historical diagnostics

Actual cached Alpaca SIP daily bars refreshed December 1 with November 30's completed session. Two overlapping closes per ETF matched exactly. 2,743 closes per ETF, January 4, 2016 through November 30, 2026. No filled or fabricated prices. Input SHA256 hashes are in the JSON. The overlap check does not establish full corporate-action or adjustment-vintage consistency, which remains unverified.

Only the first 55% is used for training. Chronological retrospective OOS begins 2021-12-29. This holdout is reused across research ideas, not untouched program-wide OOS. Neither new historical bars nor resampling count as independent forward observations. One fixed candidate, all five ETF results retained.

Executed 30,000 dependent moving-block bootstrap scenarios, 10,000 each for IWM, TLT and GLD, block size ten and seed 2026. SPY and QQQ had only two and three OOS entries; their bootstrap checks correctly skipped, zero scenarios each. Also ran 8/16/32bps position-change costs, one-extra-bar delay, buy-and-hold, historical regime windows and controls. Controls independently retain F>0.15, B<-0.15, or positive 126-bar endpoint return. These are diagnostics, not promoted alternatives. Cash interest zero, no separate dividends or terminal liquidation. Idealized close execution is not a broker fill.

| ETF | OOS total | Buy/hold | 16bps | Extra delay | Entries | Bootstrap scenarios |
|---|---:|---:|---:|---:|---:|---:|
| SPY | 21.64% | 53.57% | 21.25% | 18.11% | 2 | 0 |
| QQQ | -13.26% | 63.75% | -13.68% | -17.52% | 3 | 0 |
| IWM | 18.49% | 22.73% | 16.79% | 13.44% | 9 | 10000 |
| TLT | 0.01% | -45.08% | -2.06% | -0.35% | 13 | 10000 |
| GLD | 24.19% | 96.80% | 22.03% | 1.89% | 11 | 10000 |

All five fail robust training and stress qualification. SPY and QQQ also fail minimum holdout activity. Four fail drawdown limits, while TLT passes drawdown but its near-zero return is insufficient under stress. Exact training/fold gates, cost/delay/control and regime metrics are retained in feedback-asymmetry-validation-2026-12-01.json. No promotion or independent forward credit.

## Tests, compatibility and release accounting

761 backend tests passed in 15.02 seconds, including 23 new checks, one existing Starlette deprecation warning. Initial targeted run caught an invalid 20-return test fixture; corrected it to the documented minimum 30 and reran the full suite successfully. Tests cover independent scalar Pearson oracle, time reversal, return-sign reversal, return/price scale invariance, strict threshold, undefined correlations, prefix/future mutation, finite-window restart, first-55%-only optimization, execution shift/costs, invalid inputs and stable/adaptive provenance. Unit macro retrieval is explicitly stubbed; no live macro test claimed.

Six frontend provenance tests and 25 exact-variant ETF metadata assertions passed. Existing Strategies details consume runtime metadata; no frontend edits/build needed. No new browser visual validation claimed. Schema and all paper safeguards unchanged.

Before: 30 families, 44 seeds, 45 registered variants, 225 ETF pairs. Staged addition: one family/seed, expected 31 families, 45 seeds, 46 registered variants, 230 pairs. New provenance covers 1/1 variants and 5/5 ETF rows; expected detailed mechanism coverage 125/230 versus 120/225. Legacy gaps remain explicitly undocumented. Published/deployed revisions and actual runtime registration require post-publication verification.

Reproduce: PYTHONPATH=engine python engine/scripts/evaluate_feedback_asymmetry.py CACHE docs/research/feedback-asymmetry-validation-2026-12-01.json . CACHE requires actual sip-SYMBOL.json provider envelopes.

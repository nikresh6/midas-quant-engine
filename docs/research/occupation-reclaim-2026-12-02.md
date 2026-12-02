# Occupation reclaim, December 2, 2026

Research-only. All five ETFs fail qualification. No orders, promotion, forward credit, paper flags or risk limits changed.

## Identity and novelty

Verified nikresh6/midas-quant-engine, repository ID 1421413475. Current main and authenticated Render runtime were 08fe8cd3e7956df29dd83989d96b4a41249e8df6. Local tracked files matched Git blob hashes. Reviewed the registered 31 families, dated hypotheses, unchanged 17 open PR mechanisms, recent reports and available authenticated evidence. No migration or frontend change required.

New family occupation_reclaim, stable variant occupation_reclaim:80:126. Hypothesis: a return above a reference after prolonged time below it may indicate recovery demand that persists. This is an original economic conjecture, not observed investor flows.

Unlike PR23 drawdown recovery, this measures the count of intervening closes below a fixed reference rather than maximum drawdown depth and partial recovery. Unlike extrema_recency it does not depend on the age of the last high/low. Unlike record_pressure it does not count successive frontier advances. Unlike passage_speed it does not average first-passage waiting times. The unit-test counterexample has identical endpoints, extrema and last-extrema timing but different occupation and opposite signals. Unlike spell_hazard it neither measures consecutive negative-return spells nor estimates their next-return outcomes. No parameter was retuned after seeing performance.

## Source and exact signal

Original hypothesis using occupation-time concepts from Gerold Alsmeyer and Fabian Buckmann, An Arcsine Law for Markov Random Walks, arXiv v3 March 8, 2018: https://arxiv.org/abs/1703.00316 . Abstract and occupation definition accessed December 2, 2026. The paper studies fractions of random-walk partial sums on one side of zero. It does not establish an ETF trading edge. Extreme occupation can occur randomly; the rule does not treat 80% as statistical significance. Rolling reference, endpoint recovery and timing threshold are original unvalidated adaptations.

At each completed close take the latest 127 closes. Use the first as reference. Count the 125 intervening closes strictly below that reference, excluding both endpoints. Enter or retain long only when at least 80% of those intervening closes are below the reference and the decision close is strictly above it. Otherwise exit to cash, including warmup and equality at the decision close. Ties inside the window stay in the denominator but do not count below. Recompute the reference each bar; no persistent holding timer or requirement for a fresh crossing. Apply exposure only to subsequent returns.

Fast=80 is the inclusive percentage threshold, slow=126 is the number of intervals. Exactly 100 of 125 intervening closes are required. Integer arithmetic avoids floating threshold ambiguity. The rolling reference can change even without a new price crossing, a limitation explicitly retained in the definition. No timer, hidden persistent state, or backdated signal. Daily bars, hourly interpretation exploratory. Markets SPY, QQQ, IWM, TLT, GLD; ordered consistently adjusted positive closes required. Parent none.

Favorable hypothesis: continued demand after depressed levels recover. Failure conditions: random occupation extremes, reference-roll artifacts, false recoveries, sparse activity, gaps and costs. Full structured source, rules, parameter meanings, timeframe, regimes and adaptive lineage are version controlled in engine/midas/provenance_records.json and served by provenance.py. No invented social-media attribution.

## Actual diagnostics

Real Alpaca SIP data: 2,744 daily closes per ETF, January 4, 2016 through December 1, 2026. Refreshed December 2 with one new completed bar per ETF; two overlapping closes per ETF matched. No missing/fabricated prices. Full adjustment/corporate-action vintage consistency remains unverified despite that limited overlap check. Input SHA256 hashes are recorded in JSON.

First 55% training only. Chronological retrospective OOS begins 2021-12-30. This holdout is reused across hypotheses and is not independent program-wide validation. A newly downloaded historical close does not create a prospective observation.

All five fail the minimum-activity gate: fewer than 20 active holdout returns, even where entry count reaches five. Therefore the requested 10,000-finalist bootstrap was correctly skipped for every ETF: ZERO scenarios executed, null stress quantiles. No fabricated stress results. Historical training diagnostics, OOS, 8/16/32bps costs, one-extra-bar execution delay, buy-and-hold and regime windows were actually computed. Controls use occupation alone, price above the whole-window mean, or positive endpoint return. Cash interest zero, no separate dividends or terminal liquidation. Idealized close-based returns are not broker fills.

| ETF | OOS total | Buy/hold | 16bps | Extra delay | Entries | Active returns |
|---|---:|---:|---:|---:|---:|---:|
| SPY | -1.22% | 54.66% | -1.69% | -3.24% | 3 | 4 |
| QQQ | 1.99% | 66.72% | 1.01% | 3.52% | 6 | 14 |
| IWM | -7.72% | 23.46% | -8.90% | -9.57% | 8 | 16 |
| TLT | -3.57% | -45.58% | -4.64% | -5.30% | 7 | 18 |
| GLD | 1.43% | 95.95% | 0.62% | 0.67% | 5 | 9 |

Every candidate fails robust training and minimum activity; no stress qualification is available. Sparse positive QQQ/GLD estimates do not warrant promotion. All detailed gates, controls and windows are retained in occupation-reclaim-validation-2026-12-02.json. No new independent forward observations or paper fills.

## Tests and compatibility

782 passed, 1 warning in 15.43s. Includes 21 new occupation checks. Initial random causality fixture had no active signals; replaced with a deterministic path with entries/exits. That exposed two test-fixture integer mutation errors, corrected to floating inputs before the final full regression pass. Tests cover independent scalar oracle, inclusive threshold, ties, endpoint exclusion, strict endpoint comparison, no fresh-crossing requirement, distinction from extrema/depth, future mutation, prefix invariance, finite-window restart, scaling, first-55%-only training, next-bar accounting and stable/adaptive provenance. One existing Starlette deprecation warning. Unit macro retrieval uses an explicit offline fixture, not live macro evidence.

Six frontend provenance adapter tests and 25 per-ETF metadata assertions passed. Existing Strategies details consume exact-variant runtime metadata. No frontend edits or build needed; no new browser visual validation claimed. No schema, scheduler, database, selection gates, flags or execution changes.

Before: 31 families, 45 seeds, 46 registered variants, 230 ETF comparisons. Staged one family/seed, expected 32 families, 46 seeds, 47 registered variants, 235 ETF comparisons. New provenance 1/1 variants and 5/5 ETF rows; expected detailed mechanism coverage 130/235 versus 125/230. Legacy gaps remain undocumented. Published/deployed commit and actual registration require post-publication verification.

Reproduce: PYTHONPATH=engine python engine/scripts/evaluate_occupation_reclaim.py CACHE docs/research/occupation-reclaim-validation-2026-12-02.json . CACHE requires actual sip-SYMBOL.json envelopes.

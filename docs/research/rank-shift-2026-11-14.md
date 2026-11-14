# November 14, 2026: rank-distribution shift

Research only. Every ETF fails qualification. No promotion, orders, paper flags or risk limits changed.

## Identity, source and distinctness

Verified repository nikresh6/midas-quant-engine, ID 1421413475. Reviewed main ad17aeba78d3c595a8b503a090010235b92a1aaa, all registered families and dated hypotheses, 17 open PR summaries, recent Bayesian/spell/variance research records, pipeline, tests and provenance adapters. Baseline engine files were checked against GitHub blob hashes. Render reported the same commit; authenticated overview reported 16 families, 30 variants and 150 ETF comparisons with no errors.

New family `rank_shift`, stable variant `rank_shift:21:126`. ETF IDs prefix that variant with SPY, QQQ, IWM, TLT or GLD.

Source type: original hypothesis. Verified method source: James Yen, NIST, *Combining Information*, September 26-27, 2002, printed pages 102-105, Probability of Superiority. https://www.nist.gov/system/files/documents/2017/05/09/combine-1.pdf . Title and relevant section accessed November 14, 2026. The notes describe comparing every observation in one sample with every observation in another, giving half credit for ties. They do not propose or validate ETF trading. The trading adaptation and fixed threshold below are original research choices.

Hypothesis: a broad improvement in return ranks relative to older observations may persist without relying on a few extreme mean-return gains. Unlike the Gaussian Bayesian mean-shift family, no prior, noise scale, break posterior or expected-return forecast is estimated. Unlike ordinal_lift, it does not classify within-sequence permutations or learn next-return labels. Unlike momentum, acceleration and maximum-return cooling, it compares every cross-window pair, not means, price endpoints or extremes. A unit test exhibits equal-mean samples with opposite rank evidence. This is a distinct distributional feature, although its economic continuation thesis overlaps trend research; independence from existing strategies is not asserted.

## Exact predeclared rule

After completed bar t, form the latest 126 simple close returns, requiring 127 closes. Recent sample is the last 21 returns; reference sample is the preceding 105 returns, with no overlap. For each recent/reference pair, score 1 if the recent return is larger, 0.5 for an exact tie, and 0 otherwise. Average these scores. Enter or retain a long target only if the fraction is strictly greater than 0.60 AND the median recent return is strictly positive. Exit to cash otherwise, including insufficient history. Decisions apply only to subsequent returns. No hidden persistent state.

Fast means recent return count. Slow means total return count, so slow-fast is the older reference count. Only (21,126) is registered. Valid adaptive windows require integer fast >=5 and slow-fast >=20, with the existing slow <=260 limit. Thresholds were fixed before viewing results and not retuned after failure. Daily hypothesis; any hourly use is exploratory and evidence remains separate.

The statistic is a descriptive effect size, not a p-value, profit probability or independent observation count. The 2,205 pair comparisons reuse 126 returns. No iid significance calculation or full stochastic-dominance claim is made. Increasing transformations of returns preserve the pairwise score, unlike mean-based forecasts. Rank methods can ignore rare but economically large losses. Favorable conditions would be sustained broad distribution improvement. Failure cases include temporary shifts, variance changes, serial dependence, large negative tails and turnover costs.

## Validation actually performed

445 backend tests passed with one existing Starlette/httpx deprecation warning. Nineteen new cases check a separate scalar pair oracle, ties, complementary ranks, equal means with different rank evidence, order/monotone invariance, exact disjoint signal windows, warmup, future mutation, prefix and bounded replay, price scaling, next-bar cost accounting, invalid inputs/parameters, first-55%-only training under holdout mutation, registration and parent provenance.

The first new oracle test caught rounding at exactly 0.60. Counting integer rank wins before division fixed the issue; the final full suite passed. An initial broad run attempted unrelated FRED access, which automatic review blocked. The successful complete run disabled outbound network connections in a local test harness. No product network behavior was changed. Earlier setup path errors were corrected and are not counted as test passes.

Six existing frontend provenance tests and 25 assertions for the new five ETF metadata adapters passed. No frontend source, schema, migration, dependency, scheduler or execution code changed. No frontend build or desktop/mobile visual validation is claimed. Existing Strategies details consume the per-variant backend provenance.

## Actual historical data and failed results

Actual cached Alpaca SIP daily bars through November 6 were extended with newly retrieved November 9-13 data. Two overlapping closes matched exactly for every ETF. Each has 2,733 daily bars, January 4, 2016 through November 13, 2026. First 1,503 closes are training; chronological holdout starts December 21, 2021. Full metrics, training folds, ETF/SPY benchmarks, chronological windows, input hashes and stress aggregates are in the accompanying JSON.

Connector corporate-action adjustment remains unspecified and independently unverified. Generic pipeline adjustment labels are overridden in this report's runner. This historical holdout has been reused across earlier ideas, so it is retrospective diagnostic evidence, not independent program-level validation. No forward observations or broker fills were created by the backtest.

| ETF | Holdout cumulative return | Buy and hold | Entries | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: |
| SPY | 2.81% | 65.67% | 12 | -1.631 |
| QQQ | 13.38% | 78.45% | 15 | -0.649 |
| IWM | -4.11% | 30.74% | 18 | -1.285 |
| TLT | 6.14% | -47.02% | 16 | -0.978 |
| GLD | -13.00% | 112.56% | 29 | -1.049 |

All five had sufficient activity for 10,000 dependent block-bootstrap scenarios each, 50,000 total, block length 10, seed 2026. Every ETF failed robust training and stress-positive gates. None qualifies despite some positive cumulative point estimates. Bootstrap resampling adds no independent sessions.

At 32 basis points per transition, returns are SPY -2.95%, QQQ 5.49%, IWM -12.07%, TLT -1.71%, GLD -24.30%. An extra full-bar execution delay produces 3.68%, 14.84%, 2.80%, -5.47% and -18.64%, respectively. TLT's positive result reverses under delay and higher costs.

The ablation retaining only a positive recent median returns 20.82%, 70.26%, -14.23%, -39.66% and 43.62%. The pairwise filter improves that control only for IWM and TLT, but neither qualifies. Results do not justify the proposed edge. No OOS asset winner is selected for trading.

Base strategy accounting charges 8 basis points on each position transition; doubled and quadrupled costs are reporting-only stress. Buy-and-hold pays 8 basis points at entry, while the pipeline's legacy baseline amortizes that cost. No additional dividends, cash interest or terminal liquidation are modeled. Close-to-close modeled returns are not actual execution fills or paper sleeve P&L.

## Provenance and release

Durable registry `engine/midas/provenance.py` records original/adapted distinction, verified method URL and author, access date, exact entry/exit rules, parameters, timeframe, regimes and parent lineage. New coverage: 1/1 variant and 5/5 ETF identities. Existing historical provenance is preserved. No adaptive challenger was accepted in this run.

Addition is one family, one variant and five ETF comparisons. Expected registry becomes 17 families, 31 variants and 155 comparisons. A commit is not deployment evidence; verify Render commit and authenticated runtime IDs after publication. Backend-only commit uses [skip netlify], with no frontend or preview build requested.

Preserve first-55%-only selection, chronological OOS, 10,000 finalist scenarios, 60 genuinely observed forward sessions, $1,000 paper cap, 20% ETF cap, 8%/10% controls, cash-only long positions, both opt-ins and permanent live-money prohibition. No paper flags or qualification gates changed.

Reproduce with `PYTHONPATH=engine python engine/scripts/evaluate_rank_shift.py CACHE OUTPUT_JSON`. CACHE must contain actual Alpaca sip-SYMBOL.json envelopes. Their hashes are recorded; raw provider data is not committed. Price-adjustment verification and independent future evidence remain blockers to any promotion, not reasons to label this research as successful trading.

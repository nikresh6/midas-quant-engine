# November 15, 2026: uncertainty-filtered latent trend

Research only. Every ETF fails qualification. No paper flags, orders or risk limits changed.

## Identity, review and source

Verified nikresh6/midas-quant-engine, repository ID 1421413475. Base main and Render revision: 49a3cc1e33f2c342a9eb4ea8043a71f258bcdab5. Reviewed current engine, all registered families and dated hypotheses, 17 open PR summaries, recent research reports and actual authenticated registry. Baseline engine blobs matched GitHub. Authenticated overview had 17 families, 31 variants, 155 ETF comparisons and no errors. No competing PR is imported or overwritten.

New stable family `latent_trend`, variant `latent_trend:21:126`. Prefix the variant with SPY, QQQ, IWM, TLT or GLD for ETF identity.

Source type: original hypothesis. Method source: statsmodels developers, *State space modeling: Local Linear Trends*, official documentation, accessed November 15, 2026: https://www.statsmodels.org/stable/examples/notebooks/generated/statespace_local_linear_trend.html . Model equations and implementation documentation were read. The source represents observations through a latent level and evolving slope with state and measurement noise. It supplies no ETF profitability evidence. No individual author or publication date is asserted. This trading rule uses fixed covariance ratios and plug-in noise, not the documentation's maximum-likelihood fit. No statsmodels runtime dependency is added.

Hypothesis: persistent latent price drift that exceeds model uncertainty may be more useful than a raw positive trend sign. Unlike the existing moving-average crossover, it estimates level and velocity with a two-state measurement-update model. Unlike Bayesian single-break drift it does not compare regime partitions. Unlike OU it has evolving slope rather than mean reversion to a fixed equilibrium. It shares the economic continuation thesis of trend strategies, and portfolio independence is not claimed. The control removes the uncertainty requirement to test its incremental value.

## Exact rule fixed before evaluation

At close t, use only the last 127 completed log closes, corresponding to slow=126 return intervals. Initialize state (level,slope)=(first log close,0) and covariance R times identity. Set R to the sample variance (ddof=1) of the 126 log returns, floored at 1e-12. Transition matrix is [[1,1],[0,1]], observation vector [1,0], process covariance diag(0,R/21^3), observation variance R. Fast=21 governs slope smoothness, not a moving-average window. Predict and update on each of the remaining 126 closes. The first close initializes the state and is not processed twice. Use Joseph-form covariance updates.

Enter or retain a long target only when the terminal filtered slope exceeds 0.0016 + 1.645 times the square root of terminal slope variance. Otherwise exit to cash, including warmup. Positions earn subsequent returns only. No shorting, margin or persistent hidden filter state. Restarting from the identical finite window makes bounded replay well defined. Cache only fixed linear weights and normalized covariance; never cache price data. Common covariance scaling permits the cached result to match a direct sequential filter.

Noise is estimated using the entire currently available window, then used for that window's filter. This is causal for the terminal decision, not a claim that intermediate states used only their own prefixes. Earlier terminal signals are computed afresh from their own windows. No backward smoother or future data is used. The first 55% still governs strategy selection. No threshold was changed after seeing the holdout.

The 1.645 multiplier is a model uncertainty buffer, not an empirically calibrated confidence level or probability of profit. Plug-in R ignores noise-estimation uncertainty and is not an independently estimated observation-noise variance. Fixed covariance ratios, Gaussian assumptions and correlated market errors may be wrong. Favorable conditions would be smooth persistent trends with stable noise. Failure cases include jumps, reversals, changing volatility, correlated errors and underestimated uncertainty. Daily hypothesis; hourly use is exploratory and separate.

## Actual tests and compatibility

463 backend tests passed, one existing Starlette/httpx deprecation warning. Eighteen new cases cover an independent scalar sequential filter oracle, translation/noise scaling, flat/rising/falling paths, full-signal oracle, prefix/future mutation, bounded replay, price scaling, next-return cost accounting, invalid inputs/parameters, first-55%-only selection invariance and adaptive parent provenance. A standalone run of the 18 new tests also passed. These synthetic checks establish mechanics, not alpha.

Two initial full-suite attempts were blocked by automatic review because an existing test path tried an unrelated FRED request. Socket/DNS guards alone did not resolve the review block. The successful full run replaced the macro refresh default fetcher with a local RequestException fixture before collection, removing the external request path. Network-dependent macro refresh was therefore not integration-tested. Production code and the macro adapter are unchanged.

Six frontend provenance tests and 25 new ETF metadata-adapter assertions passed. Existing Strategies details consume the verified per-variant runtime metadata. No frontend source/build or visual UI validation is claimed. No schema, migration, execution, scheduler or dependency changes are needed. Existing 60-session forward and all paper-only safeguards are unchanged.

## Real historical evaluation, not forward evidence

Fresh Alpaca SIP request through November 14 returned data ending November 13. Cached history through November 6 was extended with November 9-13 observations; two overlapping closes per ETF matched exactly. Each ETF has 2,733 bars from January 4, 2016 to November 13, 2026. No additional market session has closed since the November 14 report. First 1,503 closes are training; chronological holdout starts December 21, 2021.

Connector adjustment remains unspecified and independently unverified. The runner overrides generic pipeline adjustment labels. This holdout has been reused across research ideas; it is retrospective diagnostic evidence, not an untouched program-level test. No new independently observed forward sessions or actual paper fills were generated.

| ETF | OOS cumulative return | Buy and hold | Entries | Active bars | Bootstrap scenarios | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SPY | -2.11% | 65.67% | 9 | 130 | 10,000 | -1.200 |
| QQQ | -0.90% | 78.45% | 16 | 226 | 10,000 | -0.922 |
| IWM | -19.24% | 30.74% | 15 | 190 | 10,000 | -1.460 |
| TLT | 4.95% | -47.02% | 3 | 50 | 0 | Unavailable |
| GLD | 15.32% | 112.56% | 15 | 278 | 10,000 | -0.446 |

All fail robust training and stress qualification. TLT has only three entries and correctly skips bootstrap under existing activity rules. Actual simulations total 40,000 dependent block-bootstrap scenarios, block length 10, seed 2026. Resampling contributes no independent observations. No candidate is promoted.

At 32 basis points per transition, cumulative returns are SPY -6.27%, QQQ -8.25%, IWM -24.86%, TLT 3.45%, GLD 7.29%. With one extra bar of delay they are 3.92%, 6.23%, -15.06%, 4.58% and 18.10%. The same filtered slope without the uncertainty buffer returns 3.58%, 34.59%, -9.15%, -7.43% and 48.52%. The buffer improves only TLT, which is too sparse and still fails qualification. This does not support the proposed edge.

Full JSON records training folds, chronological OOS, costs/delay, controls, ETF/SPY benchmarks, historical windows and input hashes. Base costs are 8 basis points per position change; buy-and-hold pays 8 basis points at entry. The legacy pipeline baseline amortizes that entry cost. No additional dividends, cash interest or forced end liquidation. These close-to-close model results are not broker fills or $1,000 sleeve returns. Raw provider prices are not committed.

## Provenance and delivery

Version-controlled `engine/midas/provenance.py` records source, access, original/adapted status, exact rules, parameters, timeframe, favorable/failure regimes and parent lineage. Coverage for the addition is 1/1 variant and 5/5 ETF identities. No adaptive challenger was accepted. Historical provenance remains untouched.

Expected after publication: 18 families, 32 variants, 160 ETF comparisons. Verify actual Render revision and authenticated runtime registration separately; this report is not deployment evidence. Backend-only publication uses [skip netlify], with no frontend or preview build requested. Existing unrelated release work is preserved.

Reproduce: `PYTHONPATH=engine python engine/scripts/evaluate_latent_trend.py CACHE OUTPUT_JSON`, using actual cached Alpaca sip-SYMBOL.json envelopes with the recorded SHA-256 hashes. Failed qualification, price-adjustment uncertainty and absence of independent forward evidence block promotion. No gate, paper opt-in or live-money prohibition is changed.

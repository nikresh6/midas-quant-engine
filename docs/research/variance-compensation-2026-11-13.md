# Variance compensation research, November 13, 2026

Research only. All five candidates fail qualification. No paper authorization, flags, orders or risk limits changed.

## Hypothesis and source

Stable family `variance_compensation`, variant `variance_compensation:21:126`. ETF comparisons use SPY, QQQ, IWM, TLT and GLD. This is an original daily ETF adaptation of the conditional risk-return hypothesis, not a replication of the source estimator.

Eric Ghysels, Pedro Santa-Clara and Rossen Valkanov, *There is a Risk-Return Tradeoff After All*, NBER Working Paper 10913, November 2004: https://www.nber.org/papers/w10913. Source type: preprint. Accessed November 13, 2026 through the indexed NBER abstract. Direct page access returned 403; the full paper was not read. The abstract reports a positive relation between conditional variance and expected aggregate equity returns using mixed-frequency variance estimation. This implementation instead fits a simple rolling regression of daily returns on strictly preceding realized variance. Its application to bond and gold ETFs is an unverified extension.

Unlike existing volatility filters, variance-ratio persistence, MAX cooling or volatility targeting, the new signal estimates whether higher lagged variance has actually predicted greater subsequent return. It requires both a positive estimated relationship and positive forecast compensation.

## Exact causal rule

At completed bar t, take the last 126 simple returns, requiring 127 closes. Construct 105 response pairs. Each response uses only the sample variance of the strictly preceding 21 returns as its predictor. Standardize predictors within those observed pairs and fit OLS with an intercept. Predict the next return using variance of the latest 21 observed returns.

Target long only when the fitted standardized slope is positive, forecast return exceeds 0.0016, and current predictor variance is within the fitted predictor range. Otherwise target cash, including warmup, constant variance and unavailable fit. No short positions. Exit when any condition ceases to hold. Backtests apply the completed signal to the following bar return and charge 8 basis points on each position change. Forecast threshold is not an independently verified execution-cost estimate. Daily bars are evaluated here; hourly use remains unevaluated.

Fast means 21 preceding returns in each variance estimate. Slow means 126 total returns in the regression buffer. Parameters and threshold were fixed before evaluation. Rolling coefficients can incorporate later observations only after those observations have occurred; they are not frozen coefficients trained once. Parameter selection still uses the first 55% only. No post-result parameter tuning occurred.

Expected favorable regime: stable positive conditional risk compensation and variable but in-range variance. Failure cases: noisy daily mean estimation, negative volatility feedback, unstable risk prices, outliers and inappropriate transfer of equity economics to TLT or GLD.

## Real historical evaluation

Actual cached Alpaca SIP envelopes were extended with November 9 through 12 bars retrieved in this run. Two overlapping closes per ETF matched exactly. Each ETF has 2,732 bars from January 4, 2016 through November 12, 2026. Training ends December 17, 2021, with 1,502 closes. Chronological holdout starts December 20, 2021. This holdout has been reused across research ideas and is retrospective diagnostic evidence, not independent validation of the discovery process.

Corporate-action adjustment is unspecified by the connector and not independently verified. The runner corrects generic pipeline adjustment metadata accordingly. No separate dividends, cash interest or terminal liquidation are added. Buy-and-hold pays 8 basis points on initial entry. Full metrics, input hashes, chronological windows, controls and gate outcomes are in the accompanying JSON. These are modeled returns, not broker fills.

| ETF | Holdout cumulative return | Buy and hold | Entries | Bootstrap scenarios | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: | ---: |
| SPY | -5.21% | 64.50% | 34 | 10,000 | -1.287 |
| QQQ | -18.22% | 78.64% | 51 | 10,000 | -1.480 |
| IWM | 26.02% | 29.32% | 27 | 10,000 | -0.394 |
| TLT | -6.77% | -47.19% | 7 | 0 | Unavailable |
| GLD | -21.22% | 111.33% | 16 | 10,000 | -1.969 |

TLT has only 11 active holdout bars, below the existing activity minimum. Its bootstrap was not run. The other four received 10,000 dependent block-bootstrap scenarios each, totaling 40,000. Resampling adds no independent forward observations. All candidates fail robust-training and stress qualification.

At 32 basis points per position change, cumulative returns are SPY -19.51%, QQQ -36.03%, IWM 10.70%, TLT -9.86% and GLD -27.07%. With an additional one-bar execution delay they are 1.99%, 1.15%, 8.30%, -5.40% and -8.07%, respectively. The same-response intercept-only ablation returns -2.70%, -18.00%, -26.52%, 0% and 14.67%. Only IWM improves on that ablation, and it still fails qualification. Delay sensitivity and weak stress results undermine a robust edge claim.

## Actual tests and integration

426 backend tests passed with one existing Starlette/httpx deprecation warning. This includes 16 new cases covering independent least-squares calculation, predictor/response timing, warmup, finite replay, prefix invariance, future mutation, scale invariance, invalid inputs, next-bar costs, first-55%-only selection invariance and registry/provenance integration. Synthetic fixtures verify implementation behavior, not profitability. Six frontend provenance tests passed; 25 assertions checked the new five ETF provenance adapters. No frontend build or desktop/mobile visual validation was performed because no frontend source changed.

Durable provenance is in `engine/midas/provenance.py`, including source-access limitation, exact rules, parameter meaning, regimes and parent lineage. The new variant and all five ETF mappings are documented. The existing Strategies provenance adapter is reused. Publication and runtime visibility require separate verification after commit; this report alone is not deployment evidence.

Baseline registry: 15 families, 29 variants, 145 ETF comparisons. Addition: one family, one variant, five ETF comparisons. Expected resulting registry: 16 families, 30 variants, 150 comparisons. No independent forward observations or paper fills were generated by this evaluation. All existing paper gates remain in effect.

Reproduce with `PYTHONPATH=engine python engine/scripts/evaluate_variance_compensation.py CACHE OUTPUT_JSON`, using the recorded Alpaca envelope files. Raw envelopes are not committed; their SHA-256 hashes are recorded in JSON. Historical inputs require authorized data access.

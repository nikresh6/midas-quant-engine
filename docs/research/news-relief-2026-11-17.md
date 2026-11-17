# November 17, 2026: asymmetric news-impact risk relief

Research only. All five ETFs fail qualification. No paper activation, orders, risk-limit changes or promotion.

## Identity, source and distinctness

Verified nikresh6/midas-quant-engine, repository ID 1421413475. Current main and actual Render revision: c4545da7888df6fb2e88d26397fb0d29da5e4606. Reviewed current registered families and dated hypotheses, 17 open PR summaries, recent reports, signal/provenance/pipeline contracts and authenticated registry. Baseline: 19 families, 33 variants, 165 ETF comparisons. No concurrent release or pending PR code is overwritten.

New family `news_relief`, stable variant `news_relief:21:126`, with SPY/QQQ/IWM/TLT/GLD prefixes for asset identities.

Source type: original hypothesis. Method inspiration: Robert F. Engle and Victor K. Ng, Measuring and Testing the Impact of News on Volatility, NBER Working Paper 3681, April 1991, https://www.nber.org/papers/w3681 . Accessed November 17, 2026. The NBER indexed abstract and publisher indexed abstract/introduction were accessed. Direct NBER page and PDF returned 403; the full paper was not read. The authors study asymmetric effects of news on subsequent volatility. This original ETF rule is not a replication of their fitted ARCH models or evidence of transferable alpha.

Hypothesis: when negative shocks historically amplify risk more than positive shocks, a forecast of lower near-term risk may identify safer exposure during positive drift. Here news means raw observed returns, not headlines or a text-news feed. Squared returns proxy conditional second moments, not centered innovation variance. Equity motivation may transfer poorly to bonds and gold.

Distinctness: the model predicts next squared returns from signed lagged squared returns. Yesterday's threshold_response predicts signed returns themselves. variance_compensation predicts returns from earlier variance, the opposite response direction. Existing volatility breakouts use realized volatility bounds rather than estimating shock propagation. Pending downside_balance PR 17 uses negative squared-return shares, not labeled lag/outcome pairs. Variance cooldown PR 6 compares variance windows without forecasting; volatility-managed trend PR 13 scales by realized volatility. This is a new response model and risk-timing hypothesis, not a parameter rotation. Statistical independence from existing rules is not claimed.

## Frozen causal signal

At each completed close, obtain slow=126 simple returns from 127 closes. Form 125 labeled pairs with x=r[j], y=r[j+1]^2. Require at least fast=21 negative predictors and 21 nonnegative predictors. Let v=mean(x^2), which must exceed 1e-24. Fit ordinary least squares to y/v with columns [1, (x^2/v)*I(x<0), (x^2/v)*I(x>=0)]. Require rank three and finite coefficients. No constrained fitting or threshold optimization is performed.

Predict next squared return from the latest observed return using its sign branch. Reject current magnitudes exceeding the observed maximum absolute lag in that branch. Enter or retain long only if all conditions hold: mean of the 126 returns >0, normalized intercept >=0, downside slope > upside slope >=0, and forecast >0 but <0.8 times mean observed response squares. Otherwise exit to cash, including warmup and unavailable fits. Apply the position only to subsequent returns. The unknown successor never enters the regression. The latest observed return can be the final completed response and the next forecast's predictor.

Fast is minimum sign-branch sample size, not a moving average. Slow is total return-buffer size. The 0.8 threshold and coefficient restrictions were fixed before outcomes were examined. Coefficients update only with completed data, including earlier holdout observations once available; this is a causal rolling indicator, not a once-frozen regression. Parameter selection still uses only the first 55%. No retuning followed these results. Finite replay has no hidden state. Daily hypothesis, hourly use remains exploratory.

Favorable conditions would be stable downside-asymmetric shock propagation and positive drift. Failure cases include noisy squared-return estimates, changing coefficients, jumps, sparse sign samples, wrong news proxies, reversed asymmetry, missed rebounds and costly switching. No significance level, calibrated probability or return guarantee is claimed.

## Tests and compatibility

502 backend pytest cases passed with one existing Starlette/httpx deprecation warning, including 19 new cases. The new cases separately passed. They cover independent normal-equation oracle versus production least squares, complete signal agreement, sign-reversal coefficient exchange, predictor/response ordering, sparse/degenerate/extrapolation cases, prefix/future mutation, bounded replay, price scaling, subsequent-return costs, invalid inputs/parameters, first-55%-only selection and adaptive lineage metadata.

Full regression ran offline with the existing macro refresh default fetcher replaced before collection by a local RequestException fixture. External macro integration was not tested; its production code is unchanged. Synthetic tests verify mechanics, not profitability.

Six frontend provenance tests and 25 assertions for the new five ETF metadata adapters passed. The existing Strategies detail view consumes verified per-variant runtime provenance. No frontend source change, build or visual browser validation is claimed. No dependency, migration, storage schema, scheduler, execution or API contract changes are required. Historical registry entries are preserved.

## Actual historical evidence

Fresh Alpaca SIP request includes November 16. Cached history through November 6 extended with November 9-16 data, and two overlapping closes per ETF matched exactly. Each ETF contains 2,734 daily bars, January 4, 2016 through November 16, 2026. One new completed session since yesterday's report. First 1,503 closes train; chronological OOS begins December 21, 2021. The holdout is reused across research ideas and is not independent validation of the discovery process.

Connector corporate-action adjustment is unspecified and independently unverified. The runner corrects generic pipeline adjustment metadata. Raw source data is not committed; hashes are in JSON. Base costs are 8bps per position change. Buy-and-hold pays 8bps on entry, while the pipeline baseline amortizes that entry cost. No additional dividends, cash interest or terminal liquidation are modeled. Close-to-close returns are not broker fills or paper-sleeve dollar returns.

| ETF | OOS return | Buy/hold | Entries | Active bars | Bootstrap scenarios | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SPY | 4.60% | 62.51% | 15 | 89 | 10,000 | -1.210 |
| QQQ | 9.46% | 73.69% | 24 | 68 | 10,000 | -0.986 |
| IWM | 6.54% | 28.57% | 14 | 40 | 10,000 | -1.035 |
| TLT | 0.00% | -47.02% | 0 | 0 | 0 | Unavailable |
| GLD | 0.00% | 111.05% | 0 | 0 | 0 | Unavailable |

All fail robust training, informative training activity, stress positivity and two-positive-fold gates. Actual 30,000 dependent block-bootstrap scenarios total, block length 10, seed 2026. TLT/GLD correctly skip stress because no holdout entries occur. Resampling contributes zero independent forward observations. No candidate is promoted.

At 32bps per transition, SPY/QQQ/IWM return -2.67%, -2.45%, -0.40%; TLT/GLD remain inactive. One extra full-bar delay yields 9.79%, 7.56%, 4.37%, 0%, 0%. This is a delay sensitivity check, not a next-open fill simulation.

Control 1 fits symmetric squared-return response using one lag-square coefficient, with the same sample, support, positive drift and 80% risk threshold. Returns are -0.61%, 0.50%, 7.48%, 0.15%, -7.93%. Asymmetry improves SPY/QQQ point estimates but not IWM, and inactivity is not proof of edge for GLD. Control 2 holds whenever the same 126-return mean is positive; returns are 39.30%, 55.41%, 7.63%, -36.51%, 94.34%. Lower exposure changes these comparisons; no calibrated or risk-matched alpha claim follows. Stress and training failures outweigh encouraging point estimates.

JSON preserves training folds, OOS, ETF/SPY benchmarks, 16/32bps costs, delay, both controls, historical windows and input hashes. Repeated training-scenario detail arrays are omitted with counts and remain reproducible. Reproduce: `PYTHONPATH=engine python engine/scripts/evaluate_news_relief.py CACHE OUTPUT_JSON`, using actual Alpaca sip-SYMBOL.json envelopes.

## Provenance and delivery

Version-controlled engine/midas/provenance.py records stable IDs, source type/title/URL/authors/access limitations, original/adapted status, mechanism, exact entry/exit rules, parameters, timeframe, regimes and lineage. New coverage is 1/1 variant and 5/5 ETF identities; no claim of complete legacy provenance. No adaptive challenger was accepted.

Expected resulting registry: 20 families, 34 variants, 170 ETF comparisons. Verify actual deployed SHA and authenticated IDs/provenance after publication; this report alone does not demonstrate deployment. Publish only seven reviewed research files using a main-head concurrency check and [skip netlify]. No frontend or preview build requested.

Zero independent forward sessions and zero actual paper fills were generated by these tests. Failed qualification, absent forward evidence and unverified adjusted-data consistency block promotion. Existing 60 independently observed sessions, $1,000 sleeve, 20% ETF cap, 8%/10% controls, dual opt-ins and permanent live-money ban remain unchanged. Paper execution remains disabled.

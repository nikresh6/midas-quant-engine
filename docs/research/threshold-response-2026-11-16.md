# November 16, 2026: asymmetric threshold return response

Research only. All five ETF candidates fail qualification. No paper flags, orders, approval records or risk gates changed.

## Identity, review and provenance

Verified nikresh6/midas-quant-engine, repository ID 1421413475. Base main and actual Render revision were 668e05c377c7d6583cd24258507667a16767064d. Reviewed registered families, dated hypotheses, 17 open PR summaries, recent reports, current signal/provenance/pipeline contracts and authenticated runtime registry. Baseline: 18 families, 32 variants, 160 ETF comparisons. No pending PR was imported or overwritten.

Family `threshold_response`, stable variant `threshold_response:21:126`. ETF IDs prefix this with SPY, QQQ, IWM, TLT or GLD.

Source type: original hypothesis. Method source: Bruce E. Hansen, Inference in TAR Models, Studies in Nonlinear Dynamics and Econometrics, April 1997. Verified author-hosted PDF https://users.ssc.wisc.edu/~behansen/papers/snde_97.pdf , accessed November 16, 2026. Abstract, introduction and sections 2.1-2.3 were read. The paper describes regime-dependent autoregression and illustrates unemployment behavior. It does not establish ETF alpha. This original trading adaptation fixes a zero threshold and one-bar lag instead of estimating threshold and lag as in the paper.

Hypothesis: the response to a prior gain may differ from the response to a loss, so a pooled linear forecast can hide useful conditional behavior. Unlike pending conditional-serial-reversal PR 20, this estimates a conditional intercept and slope without demanding negative autocorrelation or a preceding loss. Unlike OU, it models returns rather than reversion of price levels. Unlike ordinal patterns, it retains magnitudes and fits a response function. Unlike spell hazard, it does not condition on loss-run duration. It can predict continuation or reversal in either sign regime; independence from other strategies is not claimed.

## Exact rules fixed before evaluation

At each completed close use the last 126 simple returns, requiring 127 closes. Form 125 completed pairs (r[j],r[j+1]). Select pairs whose predictor is negative if the latest return is negative, otherwise nonnegative. Fast=21 is the minimum matching pair count. Slow=126 is the total return count. Require predictor centered sum of squares >1e-24 and current return inside the selected predictor range. Fit OLS with intercept and slope, then predict the next return from the latest return. Enter or retain long only when forecast >0.0016. Otherwise cash, including warmup, insufficient observations, constant predictors and extrapolation. The 16bps forecast threshold is a fixed research assumption, not independently verified execution cost.

The final observed return may be the response in the last completed pair and the predictor for the unknown successor. That successor never enters the fit. Decisions earn only subsequent returns. The rolling fit can use earlier holdout observations once they have occurred, as a predeclared causal indicator; it is not a globally frozen regression. Parameter selection remains first-55%-only. No threshold or parameter was changed after seeing outcomes. Finite windows permit identical bounded replay and restart behavior. Daily hypothesis; hourly application is exploratory and separately evaluated.

Favorable conditions would be stable asymmetric serial dependence with sufficient regime samples. Failure cases include noisy conditional mean estimates, thin samples, regime shifts, outliers, an inappropriate zero boundary and frequent switching costs. No calibrated profit probability or inference test is claimed.

## Actual tests and compatibility

483 backend tests passed with one existing Starlette/httpx deprecation warning. Twenty new cases test independent least-squares agreement, sign conditioning versus pooling, completed response timing, zero boundary, degenerate/sparse/extrapolation cases, prefix and future-mutation invariance, finite replay, price scaling, next-return cost accounting, invalid inputs/parameters, first-55%-only selection and lineage metadata. A standalone run of those 20 cases passed too. These synthetic tests establish mechanics, not profitability.

The full suite ran offline with the existing macro refresh default fetcher replaced before collection by a local RequestException fixture. External macro integration was not tested. Production macro code is unchanged.

Six frontend provenance tests and 25 assertions for the five new ETF metadata adapters passed. The existing Strategies view consumes verified per-variant metadata. No frontend source/build or visual browser validation is claimed. No schema migration, dependency, execution, scheduler or API shape change. Existing data and historical hypotheses remain intact.

## Real historical evaluation

Fresh Alpaca SIP request ends November 13, 2026. Cached history through November 6 extended with November 9-13 bars, with two overlapping closes per ETF matching exactly. Each ETF has 2,733 daily bars, January 4, 2016 through November 13, 2026. No new market session has closed since the previous report. First 1,503 closes are training; chronological OOS starts December 21, 2021. This holdout is reused across research ideas, so it is retrospective diagnostic evidence, not independent validation of the discovery process.

Corporate-action adjustment remains unspecified by the connector and independently unverified. The runner corrects generic pipeline adjustment labels. No separate dividends, cash interest or forced end liquidation. Base cost is 8bps per position change; buy-and-hold pays 8bps initially. Pipeline baseline amortizes its entry cost. Close-to-close modeled returns are neither broker fills nor $1,000 sleeve returns.

| ETF | OOS return | Buy/hold | Entries | Pooled AR1 control | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: | ---: |
| SPY | -16.92% | 65.67% | 207 | -5.06% | -1.327 |
| QQQ | -25.22% | 78.45% | 233 | -10.99% | -1.250 |
| IWM | -28.50% | 30.74% | 243 | -18.13% | -1.409 |
| TLT | -9.10% | -47.02% | 78 | -5.38% | -1.455 |
| GLD | -15.68% | 112.56% | 171 | -5.54% | -1.052 |

All five fail positive OOS, robust training, stress positivity and two-positive-fold gates. Each received 10,000 actual dependent block-bootstrap scenarios, totaling 50,000, block length 10, seed 2026. Resampling adds zero independent observations. No promotion.

The pooled AR1 control uses identical completed pairs and forecast/support requirements but removes sign conditioning. It outperforms the candidate on every ETF. At 32bps per transition returns are -69.37%, -75.63%, -77.73%, -37.53% and -62.88%. One extra bar of delay gives -18.20%, 1.03%, -29.66%, -15.83% and -11.85%, respectively. Frequent switching and unstable conditional forecasts undermine the proposed edge. No retuning follows this failure.

The accompanying JSON records training folds, chronological OOS, 16/32bps costs, delay, controls, benchmarks, historical windows and source-envelope hashes. Repeated training-scenario detail arrays are omitted with counts, reproducible with the runner. Raw provider prices are not committed.

Reproduce: `PYTHONPATH=engine python engine/scripts/evaluate_threshold_response.py CACHE OUTPUT_JSON`, where CACHE contains the five actual Alpaca sip-SYMBOL.json envelopes.

## Provenance and release

Durable `engine/midas/provenance.py` records source type/title/URL/author/access, original adaptation, hypothesis, exact rules, parameters, timeframe, regimes and parent lineage. New coverage is 1/1 variant and 5/5 ETF mappings; no assertion of full legacy coverage. No adaptive challenger was accepted. Zero new independent forward observations or paper fills were generated by this research run.

Expected registry after release: 19 families, 33 variants, 165 ETF comparisons. Publish only the seven research files with a main-head concurrency check and [skip netlify]. Verify actual Render commit and authenticated registry/provenance after publishing; this report itself is not deployment evidence. No frontend or preview build requested. Existing 60-forward-session requirement, $1,000 paper sleeve, 20% ETF cap, 8%/10% controls and permanent live-money prohibition remain unchanged.

Failed qualification and unverified price-adjustment consistency block promotion. Release is research-only, not authorization to trade.

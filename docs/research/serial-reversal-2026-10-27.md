# Conditional serial reversal, October 27, 2026

Decision: reject promotion. All five ETF candidates failed qualification. Not yet deployed.

## Hypothesis and evidence

Buying a down day may work better when adjacent daily returns have recently exhibited negative correlation. This tests conditional return dependence rather than the existing price-versus-average pullback rule, a large-shock trigger or a variance-ratio persistence filter. Unlike the preceding CUSUM proposal, it has finite memory and needs no checkpoint to reconstruct its signal after warmup.

Lo and MacKinlay, *When Are Contrarian Profits Due to Stock Market Overreaction?*, NBER Working Paper 2977 (May 1989), published in Review of Financial Studies (1990), warns that contrarian portfolio profits need not establish own-stock reversal or overreaction. Cross-security lead-lag effects can matter. Source reviewed October 27, 2026: https://www.nber.org/papers/w2977

That evidence motivates testing the dependence mechanism explicitly, not assuming all dips bounce. The single-ETF adaptation below is an unproven hypothesis, not a replication of the paper or demonstrated alpha. Negative estimated correlation is neither a significance test nor proof that the next return will be positive.

## Frozen rule and selection

For each completed close, use 126 closes, yielding 125 log returns and 124 lag-one pairs. Calculate the Pearson correlation between adjacent returns. Go long for the following return only if the latest return is negative and the correlation is strictly below -0.10, -0.20 or -0.30. Otherwise remain in cash. Degenerate centered variation stays in cash. The fast field stores the positive percentage magnitude 10, 20 or 30; slow stores 126. Both inputs to each lag pair are already observed. Current-close information cannot affect the return ending at that close.

Select the threshold using only the first 55% of prices with the unchanged training folds, historical windows, cost and delayed-execution checks. Holdout reports do not select or retune thresholds. The correlation is a rolling signal feature, not a model trained on future data. Compare against simply buying every down day after the same warmup, at equal 8 bps turnover costs. The existing close-to-close execution model is an approximation, not verified executable fills. Cash earns zero in that model.

## Actual data and diagnostic outcomes

Retrieved completed October 23 and October 26 SIP bars for SPY, QQQ, IWM, TLT and GLD, and combined them by timestamp with cached actual data through October 22. Each ETF has 2,719 bars from January 4, 2016 through October 26, 2026. There are no filled or synthetic observations. Normalized data hashes are in the adjacent JSON report.

The connector does not expose its adjustment setting. Adjustment-vintage consistency across cached and refreshed data is unverified. Thus this is a diagnostic experiment only, not validated adjusted investment performance. An explicitly adjusted full-snapshot evaluation is required before qualification. Historical dates have been reused in earlier research and are not an untouched program-level holdout. The extra completed market day does not constitute an independently observed signal outcome for this newly created strategy.

| ETF | Selected magnitude | Holdout return | Maximum drawdown | Holdout entries | Finalist simulations | Qualified |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| SPY | 10% | 6.04% | -4.60% | 46 | 10,000 | No |
| QQQ | 10% | 3.94% | -10.08% | 56 | 10,000 | No |
| IWM | 10% | -7.57% | -12.37% | 69 | 10,000 | No |
| TLT | 10% | -17.84% | -17.90% | 111 | 10,000 | No |
| GLD | 10% | -5.28% | -9.92% | 36 | 10,000 | No |

All five failed robust training and stress-positive gates. GLD also had insufficient training validation trades, so its chosen threshold is a diagnostic fallback. Adequate holdout entries allowed all five to receive the existing 10,000 ten-session block-bootstrap stress paths. No favorable individual metric overrides those failures.

A separate paired block bootstrap compares candidate and unfiltered-down-day returns using identical sampled blocks, 10,000 paths and seed 20261027. It reports the 5th/95th percentiles of annualized arithmetic mean excess return, not compounded return or a promotion criterion. Resampling and overlapping training windows do not create independent data or forward sessions.

## Tests and reproduction

117 backend tests passed in 4.84 seconds with `../.venv/bin/python -m pytest -q` from engine. New tests cover an independent correlation calculation, scaling invariance, alternating-return direction, flat/constant-drift degeneracy, warmup, threshold nesting, next-bar accounting, immutable dates, future perturbation of both signals and training selection, and exact truncated-history replay after warmup. Test prices are synthetic fixtures only; the report's market results use actual provider data.

Run the diagnostic from repository root:
`PYTHONPATH=engine .venv/bin/python engine/scripts/validate_serial_reversal.py INPUT_DIR OUTPUT_JSON`

INPUT_DIR requires sip-{SYMBOL}.json and latest-sip.json provider responses with the bars map. Raw data is not committed. Input hashes permit dataset matching; new downloads may include revisions. The script writes its report only, never SQL state, orders or forward outcomes. Test-only httpx2 was installed for the current Starlette TestClient; product dependencies are unchanged.

Reviewed main was e495372e4ebd45f2a786176782b9dfb9f4dd6d9c. Previous main registry dates are preserved; unmerged research families are not silently imported. The first-55% selection, chronological holdout, 60 independent forward sessions, 10,000 finalist stress requirement, $1,000 paper sleeve, both paper opt-ins, 8%/10% operational drawdown limits, no shorting/margin and permanent live-money prohibition are unchanged. No merge, deployment, promotion, order enablement or hosting change was performed.

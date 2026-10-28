# Horizon consensus research, October 28, 2026

Decision: no promotion. All five candidates failed qualification. Not yet deployed.

## Hypothesis and source

Agreement across short, medium and long trend horizons may reduce dependence on a single lookback. The new rule combines four fixed signals with a voting threshold, rather than rotating one existing parameter pair. This is new to this repository, not an academically novel strategy or an independent source of alpha. The horizons are correlated and nested, so four votes do not mean four independent observations.

Ari Levine and Lasse H. Pedersen, *Which Trend Is Your Friend?* (2016), explains relationships between trend filters and emphasizes implementation, diversification and risk management over treating different filters as unrelated discoveries. Source reviewed October 28, 2026:
https://www.aqr.com/Insights/Research/Journal-Article/Which-Trend-Is-Your-Friend

The paper motivates this robustness question; it does not establish the profitability of this voting rule or these five ETFs. The rule and thresholds below are a predeclared adaptation, not a replication.

## Frozen specification

At close t, each of four horizons votes positive if price[t] exceeds price[t-lag], for lag 21, 63, 126 or 252 returns. Ties vote zero. Stay long only if at least 2, 3 or 4 votes are positive, otherwise stay in cash. A complete 253-close warmup is required. The fast field stores minimum votes and slow is fixed at 253. Exposure is binary, with no shorting or leverage.

Threshold selection uses only the first 55% of prices and the existing training validation, cost, delay and historical-window checks. The final 45% is chronological diagnostic holdout. No threshold was changed after inspecting holdout results. The comparator is positive 252-return momentum with identical warmup and 8 bps turnover costs. The existing close-to-close model is an execution approximation, not evidence of actual fills. Cash earns zero in that model.

## Actual diagnostic results

Actual cached Alpaca SIP daily closes through October 22 were combined by timestamp with freshly retrieved October 23, 26 and 27 bars. Each ETF has 2,720 bars from January 4, 2016 through October 27, 2026. No missing prices were synthesized. Normalized input hashes and full diagnostics are in the adjacent JSON report.

The connector does not expose its adjustment setting. Adjustment-vintage consistency is unverified, including between cached and refreshed bars. These results cannot qualify adjusted investment performance. A full explicitly adjusted snapshot is still required. Repeated use of historical dates across research proposals means this is not an untouched program-level holdout. New bars do not retroactively create forward observations for this newly written rule.

| ETF | Minimum votes | Holdout return | Maximum drawdown | Entries | Finalist simulations | Qualified |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| SPY | 4 | 21.49% | -8.21% | 35 | 10,000 | No |
| QQQ | 3 | 63.56% | -13.51% | 23 | 10,000 | No |
| IWM | 2 | 1.12% | -24.36% | 40 | 10,000 | No |
| TLT | 2 | -47.60% | -48.19% | 55 | 10,000 | No |
| GLD | 3 | 57.63% | -25.56% | 31 | 10,000 | No |

QQQ passed the training-resilience checks and the other reported research gates but failed the stress-positive gate. Every ETF failed that stress gate; the other four also failed robust training. Positive historical returns alone do not override those failures. No candidate was promoted.

Each candidate received 10,000 ten-session block-bootstrap finalist scenarios. An additional paired comparison uses identical resampled blocks against the fixed 252-return momentum control, seed 20261028, with 10,000 paths. Its reported 5th/95th percentiles are annualized arithmetic mean excess returns, not compounded performance and not a second promotion test. Simulated paths and overlapping windows are not independent data or forward sessions.

## Validation and reproduction

123 backend tests passed in 4.78 seconds using `../.venv/bin/python -m pytest -q` from engine. Tests include independent vote calculations, exact vote thresholds, ties, flat and monotonic paths, scaling, warmup, nested thresholds, future-data perturbation, unchanged training selection, truncated-history replay after warmup, next-return costs, invalid parameters and immutable registry dates. Synthetic fixtures are used only for unit tests, not reported performance.

Diagnostic command from repository root:
`PYTHONPATH=engine .venv/bin/python engine/scripts/validate_horizon_consensus.py INPUT_DIR OUTPUT_JSON`

INPUT_DIR requires sip-{SYMBOL}.json files and latest-sip.json in the provider's bars-map schema. Raw provider data is not committed. Hashes identify inputs; later downloads can include provider revisions. The runner writes only the report and never orders, SQL records or forward outcomes. Local TestClient dependencies were installed without changing product dependency files.

This proposal is based on main e62cfc7cb434018e914724ba241c83f303da3fd7, including the October 27 TiDB admission and paper-reconciliation audit fixes. The paper-execution freeze is preserved. Prior main hypothesis dates are unchanged; unmerged research PRs are not silently imported. The 60 independent forward-session requirement, first-55%-only selection, chronological OOS, 10,000 finalist scenarios, $1,000 paper sleeve, two paper opt-ins, 8%/10% operational drawdown limits, no shorting/margin and permanent live-money prohibition remain intact. No merge, deployment, hosting change, order enablement or promotion was performed.

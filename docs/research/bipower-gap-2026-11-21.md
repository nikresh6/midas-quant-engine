# Bipower variation gap, 2026-11-21

Stable family bipower_gap, variant bipower_gap:20:126. Original research-only trading hypothesis adapted from an academic estimator. Zero qualified ETFs.

## Source and mechanism

[Barndorff-Nielsen and Shephard, Power and Bipower Variation with Stochastic Volatility and Jumps](https://doi.org/10.1093/jjfinec/nbh001), Journal of Financial Econometrics, January 2004. Accessed November 21: [Duke-hosted published PDF](https://public.econ.duke.edu/~get/browse/courses/883/Spr16/COURSE-MATERIALS/Z_Papers/BNSJFEC2004.pdf), abstract, introduction and equations 1-3. Adjacent absolute-return products support estimation of continuous variation under high-frequency assumptions, with robustness to rare jumps.

An exact high-frequency jump decomposition is not supported by this daily cache. This is explicitly a coarse-frequency proxy, not a statistical jump test. Hypothesis: positive drift less dominated by isolated large moves may persist more reliably. The binary timing rule, finite-sample n/(n-1) factor and 0.20 cutoff are our unproven choices, fixed before evaluating this candidate. No published returns are imported as a forecast.

At each completed close compute 126 log returns from 127 closes. Divide by their maximum absolute magnitude. RV=sum(x*x). BV=(pi/2)*126/125*sum(abs(x[t]*x[t-1])). Gap=max(0,1-BV/RV). Enter or retain long only if final close exceeds first close and gap is strictly below 0.20. Otherwise cash, including warmup or maximum absolute log return <=1e-12. Apply only to the next modeled return. Fast=20 is threshold in percentage points, slow=126 is log-return count. Ordered consistently adjusted positive closes required. SPY, QQQ, IWM, TLT, GLD daily bars; hourly is exploratory.

Favorable regime: persistent drift with diffuse variation. Failure conditions: clustered jumps evade the filter, sudden reversals, daily sampling invalidates high-frequency interpretation, missed profitable jumps, costs. No parent. Unlike vol_stability, this compares adjacent absolute products with total squared variation, not dispersion of rolling standard deviations. Unlike max_cooling it does not compare maxima in two windows; unlike PR 17 downside_balance it does not partition squared returns by sign. Unlike PR 11 gradual_momentum it does not count signed days. A permutation test preserves the returns and squared variation while changing the proxy. It shares continuation exposure with momentum and does not establish independent alpha.

## Audit correction

The first November 21 candidate fip_continuity duplicated PR 11, missed because the initial PR output was truncated. It was published prematurely as 428bb98c44d29263be88dd8456ac03633ff636fa and briefly deployed. This was an error, not a new discovery. Authenticated verification showed zero forward records for its five ETF identities. The correcting release removes it from all_candidates and replaces only this run's dated entry, with an explicit supersession comment. Its executable code, tests, prior JSON and provenance remain for audit and reproduction, marked WITHDRAWN_DUPLICATE. No previous dates, saved research results or database records are changed. The full 17 open PR descriptions and all registered signals were then cross-checked before choosing bipower_gap. No paper flags changed or orders submitted.

## Actual historical diagnostics

2,738 real Alpaca SIP bars per ETF, January 4, 2016 through November 20, 2026. November 20 appended to the cache after matching November 18/19 overlapping closes. First 55% training only. Chronological holdout starts December 23, 2021 with 1,233 returns. Reused holdout is diagnostic, not untouched confirmation; corporate-action adjustment consistency remains unverified. No tuning after this candidate's results.

| ETF | Holdout return | Drawdown | Entries | Active bars | Buy/hold | Stress Sharpe p05 |
|---|---:|---:|---:|---:|---:|---:|
| SPY | 24.56% | -21.32% | 27 | 929 | 47.38% | -0.418 |
| QQQ | 48.40% | -25.63% | 16 | 896 | 54.33% | -0.224 |
| IWM | -8.53% | -22.91% | 44 | 734 | 16.40% | -0.849 |
| TLT | -35.34% | -35.80% | 22 | 296 | -45.68% | -2.189 |
| GLD | 78.85% | -30.05% | 17 | 923 | 91.36% | -0.022 |

All five fail qualification. Actual finalist stress: 10,000 moving-block bootstrap scenarios per ETF, 50,000 total, all with negative lower-tail Sharpe. Individual failed gates:

- SPY: stress_positive, drawdown_limit, beats_baseline_sharpe, active_validation, robust_training.
- QQQ: stress_positive, drawdown_limit, robust_training.
- IWM: positive_oos, stress_positive, drawdown_limit, beats_baseline_sharpe, robust_training.
- TLT: positive_oos, stress_positive, two_folds_positive, drawdown_limit, beats_baseline_sharpe, robust_training.
- GLD: stress_positive, drawdown_limit, robust_training.

| ETF | 16bps | 32bps | Extra bar delay | Gap-only control | Positive-return control |
|---|---:|---:|---:|---:|---:|
| SPY | 19.19% | 9.13% | 32.80% | 60.42% | 26.81% |
| QQQ | 44.52% | 37.06% | 39.77% | 66.04% | 50.88% |
| IWM | -14.76% | -25.99% | 9.71% | 26.02% | -11.78% |
| TLT | -37.64% | -41.98% | -32.99% | -45.49% | -35.34% |
| GLD | 73.91% | 64.42% | 82.80% | 74.05% | 90.27% |

Gap-only control drops the direction filter; positive-return control drops the variation filter. Fixed ablations, not optimized selections. Primary costs 8bps per binary allocation change, 16/32bps stress and one extra full-bar delay; buy/hold costs 8bps entry. Zero-interest cash, no separate dividends or terminal liquidation. Close-based modeled returns are not broker fills. JSON includes training folds, windows/regimes, aligned SPY diagnostics, hashes and failed gates. Bootstrap samples are not forward sessions. The discarded continuity candidate also ran 30,000 scenarios earlier today, separately retained, not combined with this strategy's evidence.

## Tests and compatibility

Final full backend suite: 613 passed in 13.46s, one existing Starlette warning. This includes 20 new bipower tests and 23 retained continuity tests. An initial synthetic fixture created only cash signals, so its both-states assertion failed; the fixture was corrected to include calm and shocked periods, without changing the strategy threshold. Full suite used the offline macro fixture, no external macro integration claim. Six existing frontend provenance tests and 25 bipower metadata adapter assertions passed. No frontend change, build or visual-browser validation needed or claimed.

Tests cover scalar arithmetic, reflection/scale and ordering, flat/isolated-shock cases, exact threshold, direction, prefix/future mutation, truncated replay, next-return costs, training/holdout independence, invalid inputs, registry withdrawal and durable provenance. Existing paper/risk regression suite passed. No schema/migrations, dependency, scheduler, accounting, broker, flags or risk edits. All existing evidence gates, 60 independent sessions, $1,000 sleeve, 20% ETF cap, cash-only/long-only, 8%/10% controls and no live trading remain.

Provenance coverage: 1/1 new registered variant, 5/5 ETF identities, in executable metadata and the stable-ID provenance_records.json audit registry. Existing adaptive max_cooling:18:126 retained. Withdrawn continuity has explicit duplicate status and PR link. Existing undocumented sources are not relabeled.

Correcting release based on current main 428bb98c44d29263be88dd8456ac03633ff636fa, itself based on verified 0daa4c6fdead44b9a1c83fc93658db368e321c78. Expected active registry: 24 families, 38 seed variants, 39 total including one adaptive variant, 195 ETF comparisons. Retained withdrawn code is not counted as an active family. Verify deployed commit, absence of continuity rows and presence/provenance of all five bipower rows before reporting success. No independent forward evidence created, no fills or promotion.

## Reproduction

PYTHONPATH=engine python engine/scripts/evaluate_bipower_gap.py CACHE docs/research/bipower-gap-2026-11-21.json

CACHE contains sip-SYMBOL.json Alpaca envelopes; exact SHA-256 input digests in JSON. Raw bars and credentials are not committed.

Research timestamp: 2026-11-21T11:44:24.318206+00:00

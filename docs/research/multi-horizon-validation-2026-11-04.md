# MiDAS multi-horizon historical research, November 4, 2026

## Goal and scope

Compare strategies under three strictly separate evidence streams:

1. **Historical training:** Parameter search remains limited to the frozen first 55% of completed closes, with two chronological training folds, training-only stress checks, and daily bounded adaptive challengers.
2. **Historical evaluation:** The later reused holdout reports cumulative, Sharpe, drawdown, exact-session passive ETF and SPY benchmarks, market-regime slices, and now *reproducible sampled and nonoverlapping windows*. Holdout results never authorize model selection or orders.
3. **Genuine forward research:** A real, next-session-only observation journal remains separate. It does not inherit any historical window, bootstrap simulation, or past legacy shadow record. Qualification still requires at least 60 genuinely realized sessions and all existing execution safeguards.

This change is research-only. It does **not** activate paper trading, live-money execution, or historical-data provider switching. It does not make a profitability claim.

## Historical-window design

`engine/midas/window_validation.py` evaluates 63-, 126-, 252-, 504-, and 756-session windows where each training or holdout partition has enough real sessions. For each horizon:

- Four deterministic anchors span the available partition; two fixed-seed samples add sensitivity to where the historical window starts. Duplicate dates are removed. At most six sampled windows are stored.
- Complete disjoint chronological blocks are separately counted, so users can compare profitability across nonoverlapping periods rather than treating six overlapping samples as six independent discoveries.
- Each window reports the strategy's net return against buy-and-hold of the underlying ETF and, when fully aligned, SPY, with modeled 8-basis-point entry costs and no synthetic liquidation. A carried strategy position receives a rebased entry cost.
- The dashboard reports win and benchmark-win counts, median historical returns, worst drawdown, and profitable disjoint blocks. Examples are retained for reproducibility. No missing SPY data is interpolated.
- Window selection depends only on partition length and a fixed seed, **not** realized returns. All training windows end before the holdout boundary; all holdout windows begin on or after it.

Overlapping samples are dependent. Disjoint windows are also not assured statistically independent: markets share persistent macro regimes, and all observations originate from the same dataset. Repeating windows adds **zero independent observations**. An observed fraction of successful windows is not a probability of future profitability. The inspected holdout is *not untouched* and no result contributes to genuine forward-session counts.

The existing 100 short training execution checks, cached full-series evaluations, after-close adaptive search, stress queue, benchmark-aware historical score, and independent delayed-forward ledger remain intact. The 0-100 score formula is unchanged; its evidence version is incremented so newly computed window summaries cannot masquerade as older records. The new window diagnostics are intentionally excluded from training parameter selection and scoring until prospectively validated.

## Scheduling and compute policy

- The external scheduler checks eligibility. On a valid market-hour slot, the hourly job re-evaluates every registered candidate on real hourly history. Identical inputs are cached, so repeated ticks are not separate tests.
- Midday evaluates the latest dated hypothesis separately.
- The after-close daily job refreshes completed ETF daily bars, computes the full registry's chronological tests and cost-aware benchmarks, computes these **additional multi-horizon diagnostics once per daily evaluation**, processes training-only adaptive challengers, runs/queues bounded bootstrap stress checks, updates market-state diagnostics, and records forward signals/realizations using their original observation-date constraints.
- The 5:30 AM ChatGPT hypothesis builder and 6:30 AM readiness review are separate user automations. GitHub commits alone do not create live production research, new observed forward sessions, or broker transactions.
- No data additions can be labeled independent if they reuse prior bars. The engine does not increase its 0-100 score merely because more overlapping windows were recomputed.

## 50-year history distinction

The merged PR #32 adds bounded long-horizon macroeconomic collection, intended for **descriptive** historical context. It does not provide 50 years of actual GLD ETF market bars. The independently unverified Yahoo ETF history is staged by symbol from inception and does not replace the active 2016-onward Alpaca SIP cohort without a separate reviewed switch. Latest-revised FRED macro vintages cannot be treated as if they were available at each historical signal date. The window validation works with whichever actual provider cohort has been explicitly activated; no synthetic pre-inception ETF returns are invented.

## Release and acceptance

The feature branch must remain unmerged and undeployed until approved. Before publishing:

1. Run `PYTHONPATH=engine python -m pytest engine/tests -q`, `npm test` in `web`, and `npm run build` in `web` at the precise head SHA.
2. Confirm versioned evidence persists and the strategy-detail window tables render on mobile and desktop, including explicit unavailable SPY results.
3. Confirm the Render backend and Netlify frontend actually deploy the reviewed SHAs. A successful GitHub merge or the current Netlify version label is not production proof.
4. Check the daily scheduler actually completed, real SPY bars aligned without fabricated dates, and window counts match the frozen train/holdout boundary.
5. Check genuine forward counters and paper-execution opt-ins remain unchanged.
6. Separately verify longer-history provenance and provider adjustment quality before changing any active data source.

Existing scheduler, broker credentials, SQL schema, risk controls, and deploy settings are intentionally unchanged.

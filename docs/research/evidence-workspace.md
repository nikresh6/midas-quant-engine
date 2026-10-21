# Strategy evidence workspace

The previous dashboard ranked training scores and displayed repeated research records. A high training rank with only two entries could look convincing despite insufficient activity. Nonselected variants lacked benchmark, cost and consistency diagnostics.

This change adds a historical checklist, five fund comparisons, explanations of failed checks and per-variant cost/timing diagnostics. The October 21 revision also improves the training objective and adds a training-resilience gate. Strategy signals and the order controller are unchanged. The work does not establish a profitable strategy or add reinforcement learning.

## Historical score, version 2

| Check | Points | Requirement |
| --- | ---: | --- |
| Training resilience | 15 | At least 3 training entries, an entry in each validation fold, 10 active validation bars, and positive returns in both folds under all three training execution scenarios |
| Test trade evidence | 15 | At least 5 entries and 20 active test bars |
| Buy-and-hold comparison | 20 | Positive test return and higher Sharpe than holding the same ETF |
| Test consistency | 15 | Positive returns in at least 2 of 3 chronological sections |
| Historical drawdown | 10 | Strictly better than -15% |
| Cost resilience | 10 | Positive return at 32 bps per position change |
| Final stress test | 15 | Positive fifth-percentile Sharpe from at least 10,000 block-bootstrap scenarios |

Missing checks earn no points but are explicitly distinguished from failed checks. No saved test means no score. No active test bars means 0. Known insufficient training or test activity caps the score at 39. The weights are a fixed heuristic, not estimated profit probabilities or a statistically validated rating. The score does not correct for multiple testing.

Scores are calculated independently for each bar frequency. Daily forward progress is displayed separately, never added to the historical score and never borrowed by hourly or midday views. Fund summaries show the highest-scoring daily **candidate**, not an investment rating for the ETF. Ties use evidence coverage and strategy key, not holdout performance.

## Training selection revision, October 21

The selector evaluates three fixed scenarios inside the same first-55% training prefix: 8 bps per position change, 32 bps, and one additional bar of execution delay at 8 bps. Each has two chronological validation periods. The selection score is the lowest of those six Sharpes (each clipped to [-5, 5]), minus twice any drawdown exceeding 10%. Existing entry/activity requirements remain mandatory. Candidates with enough activity are ranked by this conservative score; if none has enough activity, the first is a clearly labeled diagnostic reference.

A new `robust_training` gate requires positive returns in both periods under all three scenarios. Even the best available training candidate can fail this gate. No threshold or scenario was tuned after viewing the holdout. This is an auditable heuristic, not a learned probability, PBO estimate, or proof of better returns. Repeated backtest selection can overfit; see Bailey et al., [The Probability of Backtest Overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf).

Every trial saves the scenario metrics and original objective for inspection. The frontend exposes the six training returns and a plain-language explanation, plus a separate score for each saved selected test. Historical score ordering never enters selection. Older records keep their original training-activity rubric and are explicitly labeled legacy; they do not acquire checks that never ran.

The evaluation version is `evidence-v2-robust-training`. Same-bar records from different evaluator versions or price fingerprints cannot share selected stress results. Previous experiments remain immutable. A new evaluator version permits a fresh record on unchanged bars without overwriting the prior method.

## Diagnostic accounting

Every candidate gets its own buy-and-hold comparison, three chronological test sections, returns at 8/16/32 bps, exposure, position-change count and a one-extra-bar delay test. Positions are shifted exactly as in the existing backtest. Costs apply to both entries and exits. The strategy inherits its position at the training boundary; buy and hold enters at that boundary and pays 8 bps once. Neither is forcibly liquidated at the end. Cash earns zero.

These diagnostics run only after the first-55%-only optimizer has selected its winner. They never feed candidate promotion or order execution. The existing qualification benchmark remains unchanged; its amortized entry-cost convention can differ slightly from the new reporting benchmark's entry-date charge.

Saved experiments include an evidence version, the first test timestamp and a SHA-256 hash of the timestamps/closes consumed. Versioned keys preserve older records and allow an updated evaluator to write new evidence at the same bar timestamp without overwriting history. Repeating the same version and data is idempotent. Reports with a different data hash cannot lend stress results to a trial. Dashboard forward coverage now supports up to 500 strategy keys instead of silently dropping records after 100.

## Limits and rollout

Historical tests are repeatedly inspected. They are not newly independent holdouts each time the job runs. Bootstrap simulations reuse historical blocks. Only training-selected candidates receive stress tests; other variants can remain incomplete. Existing hourly Sharpe uses 252 bars for annualization. The interface labels that limitation rather than comparing it with daily annual Sharpe.

Historical fills are modeled close-to-close returns, not verified execution. Shadow returns use the existing shadow accounting, not the historical position-change cost convention, and are labeled modeled. The independent 60-session gate, $1,000 paper sleeve, both execution opt-ins, 8% pause on new risk, 10% stop, long-only/no-margin rules and permanent live-money prohibition are unchanged.

No schema migration, new scheduler, hosting change or order enablement is required. Old evaluations retain missing diagnostics until a completed evaluation is produced by the updated backend. Deploy both backend and frontend after review. Do not treat the static UI version label as proof of which backend commit is running.

## Validation performed on 2026-10-20, before the selection revision

- Python: `PYTHONPATH=engine python -m pytest engine/tests -q`, **81 passed**. One pre-existing Starlette/httpx deprecation warning. Tests cover accounting, no-lookahead selection, idempotent history, mismatched data hashes, forward catalog coverage and existing paper controls.
- Frontend: `npm test` in `web`, **17 passed**. Covers rubric weights and caps, missing evidence, frequency isolation, ranking, duplicate collapse, stale report isolation and public health privacy.
- Production: `npm run build`, **passed**, followed by the production server during browser verification.
- Local integration: real FastAPI + SQLite + HTTPS backend + the unchanged Next overview proxy. Unauthorized requests returned 401 at both authentication boundaries. The authenticated proxy returned all 90 stored variants. No real broker credentials were supplied. Account data remained unavailable; no forward sessions or orders were created.
- Chromium: **14 interaction categories passed** at 1440×1000 and 390×844, with **zero JavaScript page errors**. Covered filtering, pagination, selection, hourly isolation, empty search, feedback, market audit, risk copy, mobile overflow/focus/navigation, stale response warnings and initial offline state. Desktop and mobile screenshots were visually inspected. Browser unavailable-data tests used explicit request fixtures; displayed historical evaluations came from the local engine database.
- Real-data smoke evaluation: **4,760 previously retrieved Alpaca IEX daily bars**, 952 per fund, 2023-01-03 through 2026-10-19. All 90 variants received diagnostics. Four activity-eligible training selections received 10,000 bootstrap scenarios each, **40,000 total**. GLD's selected trend had two test entries, so its bootstrap correctly remained untestable. **All five selected candidates failed existing qualification.** This was a software validation run, not a new strategy discovery or forward performance record. Corporate-action adjustment was not independently verified for this cached export. Source hash and aggregate outcomes are in `evidence-workspace-validation-2026-10-20.json`; raw vendor bars are not committed.
- Source comparison: `core.py`, `learning.py`, `paper.py`, `alpaca.py`, `api.py` and `research.py` are unchanged byte-for-byte from main commit `636eecc399c243825f647bcbc0c1caeed46fb221`.

### Design audit corrections

Replaced Inter and decorative icon navigation with locally served IBM Plex Sans/Mono and text navigation. Removed repeated result rows and the misleading prominence of the whole paper-account balance. Corrected accessible control names, made fund scores fit the mobile viewport, added return-window dates and a mobile return-to-candidates link, and removed an accidental mobile text join. Text/accent combinations checked against their darkest and selected backgrounds exceed WCAG AA's 4.5:1 text threshold. Flat fills, visible content, crisp hover states and a consistent spacing scale remain throughout. No gradient, glass, decorative animation or em dash appears in the new interface.

### Local preview

These screenshots show local historical-data validation, not the deployed app or a connected brokerage. The absent broker, scheduler and forward records are intentionally shown as unverified or unavailable.

![Strategy evidence comparison](../ui/strategies-desktop.png)

[Overview, desktop](../ui/overview-desktop.png) · [Overview, mobile](../ui/overview-mobile.png)

## Validation performed on 2026-10-21

- Python: **86 passed**, one existing Starlette/httpx deprecation warning.
- Frontend: **20 passed**. Production Next.js build passed.
- The browser verified the authenticated FastAPI/SQLite/HTTPS/Next proxy path, 90 real historical variants and no fabricated brokerage or forward records. **16 browser interaction categories passed**, with zero page errors, at 1440x1000 and 390x844. Per-test navigation was also exercised.
- Cached Alpaca IEX data: 953 daily bars per fund, 2023-01-03 through 2026-10-20. The source combines the previously retrieved October 20 export with the next completed session retrieved earlier on October 21. It is not a new live-data request. Corporate-action adjustment was not independently verified.
- All 90 variants received diagnostics and training scenarios. The revised training rule chose different parameters for QQQ, IWM and TLT than the original objective on identical data. This is a behavioral comparison, not evidence of improved future performance.
- IWM and TLT had adequate holdout activity and received 10,000 bootstrap scenarios each. SPY, QQQ and GLD were sparse and correctly skipped stress. **Zero assets qualified**, zero forward sessions were created and zero orders were submitted.
- Exact aggregate results and source hashes: [validation record](evidence-workspace-validation-2026-10-21.json).

The UI now uses warm-white solid surfaces, charcoal text, a dark navigation rail and restrained gold accents. IBM Plex Sans and Mono remain local. Final design/accessibility audit corrected dark-theme remnants, ambiguous failure copy, and implicit table headers by adding explicit column scopes. No gradients, glass panels, decorative icons, animation effects, or em dashes were introduced. Mobile fund comparisons fit the viewport and detail selection moves keyboard focus to the selected candidate.

The React review guided semantic controls and stable component state. No new frontend runtime dependency was added in this revision.

These screenshots show local validation on cached historical bars, not a live broker account or the deployed product:

- [Overview preview](../ui/overview-preview.png)
- [Research lab](../ui/research-desktop.png)
- [Strategy details](../ui/strategies-desktop.png)

**Not yet deployed to production.** Review and explicitly approve merge/deployment of both existing Midas services. No secret, scheduler, broker, hosting configuration, live-order capability, or forward-session requirement was changed.

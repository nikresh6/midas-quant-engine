# Strategy evidence workspace

The previous dashboard ranked training scores and displayed repeated research records. A high training rank with only two entries could look convincing despite insufficient activity. Nonselected variants lacked benchmark, cost and consistency diagnostics.

This change adds a display-only historical checklist, five fund comparisons, explanations of failed checks and per-variant cost/timing diagnostics. It does not change the training objective, strategy families, signals, qualification gates or order controller. It does not establish a profitable strategy or add reinforcement learning.

## Historical score, version 1

| Check | Points | Requirement |
| --- | ---: | --- |
| Training activity | 15 | Existing informative-training screen: at least 3 entries, an entry in each validation fold and 10 active validation bars |
| Test trade evidence | 15 | At least 5 entries and 20 active test bars |
| Buy-and-hold comparison | 20 | Positive test return and higher Sharpe than holding the same ETF |
| Test consistency | 15 | Positive returns in at least 2 of 3 chronological sections |
| Historical drawdown | 10 | Strictly better than -15% |
| Cost resilience | 10 | Positive return at 32 bps per position change |
| Final stress test | 15 | Positive fifth-percentile Sharpe from at least 10,000 block-bootstrap scenarios |

Missing checks earn no points but are explicitly distinguished from failed checks. No saved test means no score. No active test bars means 0. Known insufficient training or test activity caps the score at 39. The weights are a fixed heuristic, not estimated profit probabilities or a statistically validated rating. The score does not correct for multiple testing.

Scores are calculated independently for each bar frequency. Daily forward progress is displayed separately, never added to the historical score and never borrowed by hourly or midday views. Fund summaries show the highest-scoring daily **candidate**, not an investment rating for the ETF. Ties use evidence coverage and strategy key, not holdout performance.

## Diagnostic accounting

Every candidate gets its own buy-and-hold comparison, three chronological test sections, returns at 8/16/32 bps, exposure, position-change count and a one-extra-bar delay test. Positions are shifted exactly as in the existing backtest. Costs apply to both entries and exits. The strategy inherits its position at the training boundary; buy and hold enters at that boundary and pays 8 bps once. Neither is forcibly liquidated at the end. Cash earns zero.

These diagnostics run only after the first-55%-only optimizer has selected its winner. They never feed candidate promotion or order execution. The existing qualification benchmark remains unchanged; its amortized entry-cost convention can differ slightly from the new reporting benchmark's entry-date charge.

Saved experiments include an evidence version, the first test timestamp and a SHA-256 hash of the timestamps/closes consumed. Versioned keys preserve older records and allow an updated evaluator to write new evidence at the same bar timestamp without overwriting history. Repeating the same version and data is idempotent. Reports with a different data hash cannot lend stress results to a trial. Dashboard forward coverage now supports up to 500 strategy keys instead of silently dropping records after 100.

## Limits and rollout

Historical tests are repeatedly inspected. They are not newly independent holdouts each time the job runs. Bootstrap simulations reuse historical blocks. Only training-selected candidates receive stress tests; other variants can remain incomplete. Existing hourly Sharpe uses 252 bars for annualization. The interface labels that limitation rather than comparing it with daily annual Sharpe.

Historical fills are modeled close-to-close returns, not verified execution. Shadow returns use the existing shadow accounting, not the historical position-change cost convention, and are labeled modeled. The independent 60-session gate, $1,000 paper sleeve, both execution opt-ins, 8% pause on new risk, 10% stop, long-only/no-margin rules and permanent live-money prohibition are unchanged.

No schema migration, new scheduler, hosting change or order enablement is required. Old evaluations retain missing diagnostics until a completed evaluation is produced by the updated backend. Deploy both backend and frontend after review. Do not treat the static UI version label as proof of which backend commit is running.

## Validation performed on 2026-10-20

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

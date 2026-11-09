# MiDAS November 14 UI release candidate

Release branch: `release/nov14-score-transparency`. This is a frontend-only change, with no broker flags, execution policy, historical strategy signal, scheduler or database migration changes.

## Included in this release candidate

- Clickable, accessible research-score components: actual earned points divided by actual maximum points, taken from each saved evaluation's `weights` and `components`.
- A native dialog for each component with its formula, evidence interpretation and limitation, including keyboard Escape and a visible Close control.
- Component subtotal versus reported score, with an explicit explanation when the server's overall score cap applies.
- Honest treatment of missing, older, malformed or inconsistent scoring ledgers: no invented component points.
- A precise documented fallback for the original `extrema_recency:5:25` signal when an older API response lacks provenance. Verified backend provenance always takes precedence.
- Regression tests for weighting, caps, missing evidence, older scoring rubrics and provenance priority.

The current backend scoring rubric allocates 20 points to holdout Sharpe, 10 to regimes, 15 to training robustness, 10 to drawdown, 10 to evidence quality, 25 to ETF/SPY excess return and 10 to paired information-ratio excess. The UI uses the saved weights, not these hardcoded values. A historical rubric with a 25-point Sharpe category renders `x/25` if its saved ledger includes that weight.

## Not merged into this production release

- PR #28 is an obsolete Netlify-config branch. Current `main` already includes the root Next.js adapter, production-preview exclusions and build verification plugin. Copying the earlier configuration over it risks regression.
- PR #25 changes market matching, execution controls and reconciliation, but its own PR states that paper broker behavior, corporate-action adjustments and qualification remain unverified. Do not merge execution changes merely to release frontend improvements.
- PRs #5, #6, #10, #11, #14, #15, #17, #18, #19, #20, #22, #23 and #24 are historical research proposals reporting failed qualification. They predate current main and overlap substantially in core/registry code. PR #19 also identifies a replay blocker. They should remain distinct research records until individually reconciled and verified, never be mistaken for production-ready alpha.

All 15 PRs were reviewed at metadata level for this release. A blanket merge would not be a verified, conflict-free, or safe release.

## Before the first production Netlify trigger after credits reset

1. Require a green GitHub regression workflow for the release head, including Python tests, Node tests and Next.js production build.
2. Merge this frontend-only release PR to `main` without changing broker/environment flags. Confirm that the intended commit is at the head of `main`.
3. On Netlify, verify that remaining credits are actually available and trigger exactly one production deploy from `main`. Do not trigger branch previews for this change.
4. Confirm the deployed Next.js server adapter publishes server functions and routes. Then visit Overview, Strategy details and the interactive score dialog on desktop and mobile.
5. Compare one displayed component ledger with the backend API and validate any cap discrepancy. Refresh to make sure the provenance fallback does not override verified runtime data.
6. Confirm paper orders remain disabled, the research scheduler and Render API remain healthy and independent forward-session counts have not changed through the frontend release.

A green build does not guarantee production framework-adapter behavior. Inspect Netlify deploy logs and the actual site before calling the release validated.

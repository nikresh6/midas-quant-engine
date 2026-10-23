# Bounded historical training coverage

Each existing research evaluation now adds up to 100 checks per candidate:
25 distinct chronological windows, each evaluated at 8, 16 and 32 basis points
of turnover cost and with one extra bar of execution delay at 8 basis points.
Windows contain 30, 60, 90 or 126 returns and come exclusively from the validation
portion of the first 55% of prices. Hourly and daily bars remain separate.
The existing scheduler invokes this through the normal evaluation path. No new
scheduler, hosting service, orders or automation are introduced.

Windows are selected deterministically from a fixed grid without inspecting
returns. They overlap and are correlated. They are not 100 independent trials,
new market observations, or substitutes for the 60-session forward requirement.
Signals warm up on preceding training bars. Each window pays opening and closing
turnover. Short histories report the smaller actual count. Cash is not success.

Selection uses the lower of the previous six-fold-scenario score and the lower
10th percentile clipped Sharpe across window checks, each including the existing
drawdown penalty. Training resilience also requires at least 60% profitable
windows in every scenario, in addition to the original fold and entry gates.
These fixed thresholds are conservative engineering heuristics, not calibrated
probabilities or an empirically proven improvement in investment performance.
The final 45% never affects selection. Evaluation evidence version is bumped so
old and new selection results cannot lend evidence to each other.

Identical price, position and boundary inputs reuse a bounded 256-entry in-process
LRU cache. Results are copied before returning to prevent cache mutation. A
process restart recomputes checks. Existing stored experiments retain the audit
record; the cache itself is not persistent or shared between workers.

## Validation on October 23, 2026

- Backend: 91 tests passed, including holdout invariance, window bounds, entry and
  exit costs, cache isolation, cash-only failure, and honest short coverage.
- Frontend: 20 tests passed; Next production build succeeded.
- Previously retrieved real Alpaca IEX daily bars: 955 per ETF through October 22.
  18 variants x 5 ETFs x 100 checks = 9,000 historical checks.
- All five training-selected candidates failed at least one research gate.
- IWM and TLT each received 10,000 block-bootstrap simulations and failed stress.
  SPY, QQQ and GLD had insufficient holdout entries; no simulated results invented.
- Detailed selected results are in training-windows-2026-10-23.json.

The expanded score is trained and evaluated locally, not deployed. No candidate
was promoted and no execution settings changed. More historical checks expose
fragility but cannot guarantee better future returns.

UI audit: reused the existing solid palette, IBM Plex typography, disclosure and
fact-list components. Replaced obsolete six-result-only ranking copy and vague
failure copy. Added explicit correlated-window and forward-session distinctions;
older saved tests show unavailable coverage instead of fabricated counts.

Local API integration passed: authenticated Next proxy to HTTPS FastAPI and SQLite,
90 variants, no fabricated broker account or forward evidence. Browser visual QA
was attempted but blocked by the environment denying Chromium socket creation.
No visual-pass claim is made. Visual review remains outstanding before deployment.

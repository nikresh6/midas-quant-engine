# MiDAS 3 audit — 2026-11-03

**Historical baseline audit.** The subsequent production SQL/backup checks, Netlify root cause, current backend outage and final blockers supersede these initial observations; see [READINESS.md](READINESS.md).

Audited main 45a26d7, PR 25 at 5330231, PR 30 at 451ccd8, actual source and connected provider reads. No production mutation.

| Area | Exists | Missing / action |
|---|---|---|
| Registry | 21 seed variants, seven families; up to 60 adaptive variants | Production adaptive count needs authenticated TiDB access. Preserve all historical records. |
| Research | All registered variants x five ETFs hourly/daily; separate noon experiment; daily catchup | Weekday windows aren't an exchange calendar; hourly window yields eight slots, not ten. Bounded resumable work and truthful planned/actual reporting needed. |
| Statistical validation | First 55% training, two validation folds, reporting-only 45%, 100 overlapping training checks | Reused holdout is not untouched qualification. Moving 55% boundary can absorb previously inspected data. Freeze admission boundaries. |
| Bootstrap | Dependent ten-session blocks; 200 preliminary draws, 10,000 for one daily finalist | All-eligible persistent queue, coverage, CPU budget, uncertainty and negative-outcome summaries. |
| Adaptation | Training-only neighbors, six proposals/day, multiaset acceptance, audit of rejection | Repeated identical training data must not trigger more optimization; lineage/provenance and frozen cutoff required. |
| Scoring | Frontend seven-check checklist | Separate interpretable research score, effective observations, confidence, status, fit, trading eligibility; conservative weekly retirement. |
| Data | Alpaca SIP adjusted daily history from 2016; same-cutoff SQL cache, validation | Maximum actual ETF history; separated macro/proxy catalog; incremental overlap with full refresh on adjustment revisions; release-vintage alignment. |
| Storage | TiDB/MySQL TLS; local SQLite only in development; 3-attempt job leases, immutable experiments/shadows | Evidence/stress indexes and compact summaries; history-preserving retention; provider storage usage unavailable without credentials. |
| Execution | Main hard freeze; PR 25 reviewed approval bound to model/account, 60 forward sessions, reconciliation, limits, kill switch | Integrate valid safety work. Actual PAPER ledger, price adjustments and fractional limit behavior remain unverified; never authorize here. |
| Frontend | Five tabs, truthful missing-state patterns, Next server proxy and Basic auth | Research workspace redesign, tabs, historical twin detail, operating metrics; provenance from PR 30. |
| CI | Python suite and node unit tests on PR/main | Frontend production build, migration tests, browser desktop/mobile interaction and benchmark artifacts. |

## Provider observations

Render service srv-db8mhpt9fdbs7390dlf0 in user-named My Workspace: branch main; autoDeploy yes/on commit; plan free; previews off; no HTTP healthCheckPath. Connected metrics returned CPU limit 0.15 and memory limit 536,870,900 bytes; recent instance memory roughly 76–168 MB. These are observations, not capacity guarantees. Never push main during development.

Netlify existing site e344f035-dac1-42e0-a92e-49ebbe12cbe3, published deploy 6ae978a38dd73e653a044070 ready. PR 30 has a real automatic preview. No netlify.toml exists on main. Connector does not expose build settings; no authenticated browser is available for full UI inspection. Avoid previews using documented [skip netlify] commit messages and PR title plus context ignore commands. Do not lock publication alone: it still builds. Do not claim site-wide preview settings changed.

TiDB production contents, exact storage bytes, scheduler outcomes and broker-account verification require authenticated access not exposed by current connectors. Local SQLite tests cannot establish production migration compatibility or current paper readiness.

## Source evaluation

FRED/ALFRED provides vintage periods; latest revised observations cannot be used as historical publication-time inputs. Public FRED series can support descriptive long-regime research, with missing release provenance excluding them from causal matching. Yahoo/yfinance is an optional personal-research adapter, subject to vendor terms and corporate-action verification. Shiller monthly historical proxies are distinct from tradable ETF total returns, and require source/license review plus release timing before causal use. Never backfill ETF prices before inception. No new provider subscription is authorized.

Final read-only production check at 2026-11-03 07:12 UTC: Render /health reports main 45a26d7, storage connected, last actual tick 07:10 UTC, last completed job 2026-11-02 21:45 UTC. Netlify /api/health returned HTML titled Page not found. This is an existing production health-route problem, not a successful backend proxy check; verify the SSR adapter and route configuration before release.

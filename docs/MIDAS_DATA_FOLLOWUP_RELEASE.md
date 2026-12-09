# Phase 04: data-reliability release acceptance

Existing PR #42, existing Render backend, existing Netlify frontend only.
Phases 01–03 passed CI at head 10570d8 before final acceptance changes.
No database migrations, fund allocation changes, broker configuration changes
or automatic model promotion. All new scoring remains research-only.

Final changes: official defense list fallback on missing or malformed RSS,
never on 403/429. Explicit article publication metadata required; no guessed
date or timestamp. Recognize additional explicit obligation language. Defer
precise late-session/after-hours disclosures until a complete regular-session
reaction window exists. Preserve real decision time and the existing 24h gate.
Read retained prior obligation events from the existing fund ledger. Isolate
new research projections from legacy fund balances; expose safe log summaries
and a public release identifier. Add authenticated journal and failure
isolation acceptance tests using isolated SQLite fixtures.

Source references verified by published links: 
https://www.war.gov/news/rss/
https://feeder.co/discover/f57ee861b0/defense-gov-news-contracts
https://investors.boeing.com/investors/rss-feeds/default.aspx
https://investors.lockheedmartin.com/rss-feeds/
Feeder reported the defense feed working, but direct XML and Render network
access remain unverified. SAM is optional and requires a key. A missing source,
unknown novelty, no candidate or no order is not fabricated as success.

Release guard: apply docs/MIDAS_V4_RELEASE.md, including exact-head green CI,
fresh private TiDB backup and verified restore, paper configuration review.
Current production base ad4e1d367359f6cd50d1b5e4a9f6f3cb1127d10b,
Render prior deploy dep-dccd22uk1f9s73a9ep3g. No fresh backup/restore or
private broker configuration verification available through the current
connectors. Do not publish until those prerequisites or explicit owner
authorization to accept the documented risk are established for this release.
A prior release authorization is not blanket approval to waive future checks.
Keep Netlify skipped; no new spend or duplicate deploy.

Post-release acceptance: one Render auto-deploy on main, /health exact commit,
storage connected, anonymous protected journal returns 401. Authenticated
overview and fund audit should preserve prior records. Check real scheduled
early-disclosure, early-score, ETF session and SEC archive logs, source HTTP
statuses, latest market fingerprint date, IWM fill/skip audit, CPU/memory
relative to baseline. Observe completed sessions; no synthetic production
observations or forced orders. If source connectivity still fails, report
partial coverage rather than claiming a repaired provider. Existing dashboard
continues displaying legacy fund metrics. New detailed research fields are
API-only until the frontend can be published.

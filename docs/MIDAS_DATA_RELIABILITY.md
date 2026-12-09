# Phase 01: data reliability (MiDAS 4.0 follow-up)

Scope: backend only; no production deployment in this phase. No change to fund
allocation, model weights, order authorization, frozen evidence or data provider.

- SEC 403/429 responses open a persisted shared access cooldown across live scans,
  company facts and archive runs. Respect SEC fair access, do not evade blocks.
  Expose sanitized HTTP code, host, retry time, and issuer-map diagnostics.
- A missing historical daily index (HTTP 404 only) may use the official full
  quarterly master index, with strict byte bounds and exact filing-date filter.
  Transient failures never consume missing-index or terminal filing attempts.
- Keep the historical archive segregated; retain cursor, sample and provenance.
- Repair market fingerprint independently of full daily research, with a bounded
  per-session lease, actual exchange calendar and exact common completed session.
  Reuse same-provider cache if current; require a refresh when stale. Preserve
  old snapshot on failure and expose freshness status. Frozen model changes
  still require existing exact same-provider vintage recovery and audit.
- The current frontend can read existing API fields. New diagnostics are additive.
  No fabricated observations, no historical price splice, no new paid services.

Live SEC access and price-provider completeness cannot be proved using offline
fixtures. Deployment acceptance must inspect real source codes, actual latest
completed market date, fund fills and scheduler health. SEC access restrictions
may still require operator/provider action. No claim of restored live coverage.

Official documentation:
https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data
https://www.sec.gov/search-filings/edgar-application-programming-interfaces

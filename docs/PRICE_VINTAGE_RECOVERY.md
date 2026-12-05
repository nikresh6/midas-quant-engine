# Research price-vintage recovery

This release repairs daily analogue and market-fingerprint failures caused by
revised historical provider data. It does not introduce a new strategy or change
paper execution, risk limits, approvals, or independent-forward requirements.

Recovery uses the same SIP provider and a second complete fetch from January
2016. The full returned snapshot must exactly match the research input and pass
existing coverage and freshness validation. Agreement between two fetches is
reproducibility evidence, not independent corporate-action verification.

A replacement uses the parent's exact training count and end date, still inside
the first 55 percent. Matching additionally checks frozen anchor and label dates.
It runs the existing evaluation, including 10,000 bootstrap scenarios, before
activation. Passing software checks or producing a report does not qualify it
for paper trading. Reused holdouts remain retrospective evidence.

The original model key and all existing forward journals remain untouched.
Content-addressed immutable records preserve the parent model, replacement,
replacement input snapshot, access time, verification method, and lineage.
Every archive is read back before an atomic compare-and-swap activates the
research pointer. Missing archives, mismatched reads, changing vendor data, and
concurrent activation fail closed. Model IDs include parent lineage, so even a
reversion to an earlier price vintage cannot inherit that model's sessions.

New analogue revisions start with zero forward sessions. Normal contemporaneous
after-close processing can subsequently record decisions for the new ID. Manual
verification cannot create backdated decisions. The authenticated
`POST /v1/jobs/verify-research` endpoint runs retrospective research only, with
`record_forward=False`, and does not queue experimental funds or broker orders.
It retains normal job deduplication and failure records.

Health reports completed jobs with nonempty component errors as degraded. A
successful manual verification is shown separately and cannot hide a failed or
partial scheduled cycle. Recovery still requires the next eligible scheduled
jobs to succeed. Existing dashboard status and failure counts consume these
fields without a frontend build.

Tests cover revised-history recovery, fixed-boundary causality, unchanged parent
artifacts and journals, zero inherited sessions, price reversion, inconsistent
refetches, failed archival, source corruption, unsupported providers, concurrent
activation, market-fingerprint JSON serialization, partial-job reporting, and
the verification endpoint's authentication and isolation from fund work.

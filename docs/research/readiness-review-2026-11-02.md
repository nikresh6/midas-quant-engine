# Readiness review: November 2, 2026

Verified repository nikresh6/midas-quant-engine, ID 1421413475. PR 25 was draft/open/unmerged at b0f06a5daa66558560cdca081f17496f5f142265. Main remains e62cfc7cb434018e914724ba241c83f303da3fd7. Before editing, every local engine file was verified against its current PR Git blob hash; no AGENTS.md exists in the inspected tree.

## Training vintage consistency and failed evaluation invalidation

The matching model already stored a training-price SHA256 fingerprint, but evaluation did not check it. A refreshed adjusted-price series could therefore be evaluated against labels and scaling fitted on a different training vintage. The evaluator now checks the frozen training count, its position within the first 55% of supplied history, the training endpoint date, and the exact fingerprint before computing signals, statistics or forward outcomes. Ordinary appends preserve the frozen training boundary and model ID. Revisions or truncations block evaluation rather than causing automatic refitting.

A runtime failure now replaces the latest qualification status with EVALUATION_BLOCKED, historical_gates_passed=false and readiness.ready=false, while retaining previous diagnostics as explicitly stale. This prevents an earlier successful report remaining actionable after a failed evaluation. Frozen models and immutable decision/outcome rows are not rewritten. Restoring consistent history permits a fresh evaluation; a genuinely revised history needs explicit price-vintage review and a properly versioned model, not an automatic transfer of forward sessions.

This is a consistency check, not proof that the original adjusted data were economically correct. It does not solve post-training price revisions, full calendar-date fingerprinting, corporate-action entitlement, or execution-model alignment. Independent price/corporate-action verification remains mandatory. Legitimate provider dividend/split revisions can deliberately block an old frozen model until reviewed.

## Actual validation

`PYTHONPATH=engine .venv/bin/python -m pytest engine/tests -q`: **240 passed in 7.72 seconds**, one Starlette/httpx deprecation warning.

Seven new cases cover revised prices, truncation, changed boundary dates, missing fingerprint, malformed training count, append-only history, and runtime failure/recovery. The runtime case proves that the previous qualification becomes false, the model/decision records stay unchanged, no outcome is written against mismatched history, and restored original history resolves one genuinely pre-recorded synthetic test decision. Synthetic fixtures are isolated tests, not production observations.

No new strategy hypothesis, performance result, real-data bootstrap run, frontend build or desktop/mobile validation is claimed. Readiness integrity was prioritized over another unintegrated strategy proposal. The documented October 30 analog-v1 historical results remain failed diagnostics.

## Current service observations

At 2026-11-02T11:34:48Z, Render /health returned HTTP 200, commit e62cfc7cb434018e914724ba241c83f303da3fd7, storage connected, scheduler outside_window, last tick 11:30:03Z, last completed research 2026-10-30 20:45:02.534967. This is health metadata, not proof of authenticated account state or model journals.

The protected /v1/overview returned HTTP 401 without credentials. No credential was guessed, exposed or changed. Exact analog-v1 model forward counts and actual broker fills remain unverified; missing counts are not zero or inherited evidence.

https://midas-quant-engine-git.vercel.app returned HTTP 402 DEPLOYMENT_DISABLED. The hosting cause has not been established. Production frontend revision is still the old main, not PR 25. Required desktop/mobile and authenticated-data-path validation remain blocked. No hosting configuration was changed.

NOT READY. No approval, opt-in flag change, order, merge or production deployment was performed. Not yet deployed to production. No broker fills were confirmed. All existing evidence and risk limits remain intact. Dividend entitlement/accounting, real fractional limit/cancel behavior, price correctness and execution timing still need independent verification.

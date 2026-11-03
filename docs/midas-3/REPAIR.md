# Post-release initialization and coverage repair

The first v3 release was reachable but did not contain initialized daily v3 scores, stress tasks or market fingerprints. The legacy daily job key was already completed for the last market session, so catch-up skipped the new computation. Browser acceptance checked navigation and unavailable states without requiring those promised research outputs. That was insufficient release validation.

This repair versions daily and bootstrap job identities, preserves completed legacy jobs, and makes bootstrap explicitly historical-only with record_forward=False. An existing completed pre-v3 job can no longer suppress initialization; regression tests preserve legacy records and prohibit forward backfill.

The System page previously rendered the latest 15 research records as coverage, duplicating hourly rows and hiding daily history. It now uses latest per-strategy evaluations and recent records to show each fund once per actual daily/hourly frequency. Midday experiments are not a third market-data frequency. TiDB's stale information_schema estimate is separated from verified database size.

Release browser validation now requires saved scores for the full registry, five distinct twins for each fund, complete eligibility coverage and persisted 10,000-scenario results with zero independent observations added. Rendering empty panels cannot pass release acceptance.

Validation: 288 backend tests, 32 frontend tests and the production build pass. Rehearsal on an isolated restoration of the production snapshot produced 105 scores, 92 completed tasks/920,000 scenarios, 13 explained exclusions and five twins per fund. All original 1,065 shadow rows and zero paper intents/positions were preserved. Desktop/mobile checks covered all five pages and exactly ten daily/hourly coverage rows.

The user separately approved one production historical verification run to populate missing daily content. Its status and live persisted outputs are reported separately; a queued job is not claimed as completed. No new PR or additional hosted deployment was created for this repair. Applying the code repair requires a separately approved coordinated backend/frontend deployment.

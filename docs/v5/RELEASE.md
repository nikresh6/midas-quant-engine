# Releasing v5

One merge, one engine deploy, one site deploy. No new service, secret, migration or cost. Nothing here has been merged or deployed.

## What changes

- **Engine.** Adds v5 jobs after the existing ones, and five read-only endpoints under `/v1/v5/`. All new records use `v5:` keys in the existing table.
- **Site.** Five new pages (Home, Alt data, ETFs, Learn, Lab) become the front of the site. The v4 site moves to `/classic`.
- **Learning.** The new alt data model reads main-fund positions to follow their theses. It cannot change them.
- **Not changed.** Main funds, their records, broker switches, cron job and passwords.

## Before

1. CI green on the exact commit. It runs all tests, the build and both browser checks.
2. Take a TiDB backup with `engine/scripts/tidb_readonly.py` and check it with `engine/scripts/verify_backup_local.py`.
3. In Render, confirm `MIDAS_PAPER_ORDERS_ENABLED` and `MIDAS_AUTO_PAPER_ENABLED` are not `true`.
4. Write down the current Render and Netlify deploy ids, and both main fund values.

## Release, outside market hours

1. Merge to `main` once. Render deploys the engine by itself. Netlify also builds production from `main` if its automatic builds are on.
2. Open the engine's `/health`. Expect version `5.0.0` and the merged commit.
3. Publish the site on Netlify if it did not build by itself. If the site goes first, it says the engine is older and still shows the original funds.
4. Sign in. Check that both main fund values match your notes, and open `/classic`.

## First trading day

- The intraday experiment starts recording about 16 minutes after its first half-hour mark.
- ETF and company models record their first close after 4:30 PM Eastern. The existing cron window ends at 3:55 PM Central (4:55 PM Eastern), which leaves about five ticks. Optional and free: extend the cron job to 5 PM Central for more retries.
- If every tick is missed, the next morning records the close and catches up values. It does not invent a decision that should have been made before the open.
- Open **Lab**, then **System**, and confirm `ETF model` and `Alt data events` say Done. Charts and the replay report appear then.
- The next morning, check that **SEC 13D** appears under **Data sources** in System. It needs `MIDAS_SEC_USER_AGENT`, which the live fund already uses.
- Watch Render memory. The local demo peaked near 81 MB for the whole engine, but the real v4 engine averaged 255 to 299 MB of 512 MB in December.

## Stop or undo

- **Stop v5 only:** set `MIDAS_V5_ENABLED=false` in Render. Main funds continue and v5 records stay.
- **Undo the site:** republish the previous Netlify deploy.
- **Undo the engine:** roll back in Render. The old version ignores `v5:` keys. Do not delete them; they are the forward record.

## Decisions kept for the owner

1. **Release.** Merging is a production deploy.
2. **The ETF main fund.** It still runs `analog-v1`, which the audit found trails buy-and-hold. Recommended: leave it as a control and review `adaptive-etf-v5` after 60 forward sessions.
3. **Two faults in the alt data main fund.** It cannot read the SEC's daily index, and it misses almost every defence contract. Details are in the [audit](AUDIT.md). Recommended: fix both together under a new rules version, so the old record stays clean.

Expect the new company experiment to buy rarely. The historical study found nothing that beats costs, so the model now asks for more.

## Not verified before release

- The Schedule 13D reader inside the running engine. By hand it read 17 of 27 real filings from six days in December 2026 and refused the rest with a reason.
- v5 against live Alpaca responses, live TiDB and Render's memory limit. Tests use recorded shapes, SQLite and synthetic prices.

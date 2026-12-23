# Releasing v5

One merge, one engine deploy, one site deploy. No new service, secret, database migration or cost.

## What changes

- **Main funds.** At the first complete close after release, the ETF fund moves to `adaptive-etf-v5` and the alt data fund to `thesis-v6`. Values carry over to the cent. The old funds keep running as controls, and their records are never written by v5.
- **Data.** SEC daily files and late defence awards are read again. Sources are also read before the open.
- **Engine.** v5 jobs run after the existing ones. All new records use `v5:` keys in the existing table.
- **Site.** Home, Alt data, ETFs, Learn and Lab become the front of the site. The v4 site moves to `/classic` and shows the old rules.
- **Not changed.** Broker switches, cron job, passwords and environment variables. Fund trades are simulated at real opening prices. No Alpaca order is sent.

## Before

1. CI green on the exact commit. It runs all tests, the build and both browser checks.
2. Optional: take a TiDB backup with `engine/scripts/tidb_readonly.py` and check it with `engine/scripts/verify_backup_local.py`. v5 only adds rows, so nothing old is overwritten.
3. In Render, confirm `MIDAS_PAPER_ORDERS_ENABLED` and `MIDAS_AUTO_PAPER_ENABLED` are not `true`.
4. Write down both main fund values.

## Release, outside market hours

1. Merge to `main` once. Render deploys the engine by itself.
2. Open the engine's `/health`. Expect version `5.0.0` and the merged commit.
3. Publish the site on Netlify if it did not build by itself.
4. Sign in and check that both fund values match your notes.

## First day

- If the release lands between a close and the next open, both funds move at that close within a few ticks, and their first orders fill at the next open. Otherwise they move at the next close.
- **ETFs** shows the same-day replay moving forward overnight. It needs about 100 visits, so roughly a night.
- Open **Lab**, then **System**, and confirm the jobs say Done and that **SEC 13D** appears under data sources the next morning.
- Watch Render memory. The local demo peaked near 81 MB for the whole engine, but the real v4 engine averaged 255 to 299 MB of 512 MB in December.

## Stop or undo

- **Stop v5:** set `MIDAS_V5_ENABLED=false` in Render. The old funds never stopped, and v5 records stay.
- **Undo the site:** republish the previous Netlify deploy.
- **Undo the engine:** roll back in Render. The old version ignores `v5:` keys. Do not delete them; they are the forward record.

## Checked before release

- The handover and daily run on a real TiDB 7.5 server over TLS, and on SQLite.
- The overnight scan against live SEC and USAspending: 61 seconds, 49 MB.
- Every engine and site test, and both browser checks.

## Not checked before release

- v5 against live Alpaca responses. Tests use recorded shapes and synthetic prices.
- Render's real memory use with v5.
- Whether a holding in the real funds is waiting for a trusted price, which would delay that fund's handover. The Home page says so if it happens.

# Releasing MiDAS 5.1

One merge. Render deploys the engine and Netlify publishes the site by themselves. No new service, secret, database migration or cost.

## What changes

- **Adaptive Quant** opens with $10,000 at the first close after release that can still be acted on. Its first trades fill at the next open.
- **Alternative Data** moves from `thesis-v6` to `thesis-v7`. What it learned, its holdings, its value and its history carry over. It may now open small test positions.
- **Balanced ETF** keeps its portfolio, history and method. Same-day trading moves out, to Adaptive Quant.
- **Site.** Overview, Alternative Data, Balanced ETF, Adaptive Quant, Research Lab. The v4 site stays at `/classic`.
- **Sources.** The Pentagon's contract announcements were already collected. The Alternative Data fund now judges them as contracts, when the site answers.
- **Not changed.** Broker switches, cron job, passwords and environment variables. No Alpaca order is sent.

## Before

1. CI green on the exact commit.
2. In Render, `MIDAS_PAPER_ORDERS_ENABLED` and `MIDAS_AUTO_PAPER_ENABLED` are not `true`.

## Release

1. Merge to `main` once.
2. Open the engine's `/health`. Expect version `5.1.0`, the merged commit, and `memory_mb`.
3. Open the site's `/api/health`. Expect dashboard version `5.1.0`.

## First days

- Until the next close, Adaptive Quant shows its plan and its historical test, and Alternative Data shows what `thesis-v6` learned. Then all three move by themselves.
- Watch `memory_mb` in `/health`. The limit is 512.
- **Research Lab**, then its system details, shows whether each job is done.

## Stop or undo

- **Stop v5:** set `MIDAS_V5_ENABLED=false` in Render. Records stay.
- **Undo the site:** republish the previous Netlify deploy.
- **Undo the engine before its first close:** roll back in Render to `63fe961`. Nothing has been recorded under the new names yet.
- **After its first close, do not roll the engine back to 5.0.** Tested: 5.0 cannot read the new strategy's name, so its overview fails. Use the stop switch and fix forward. No record is damaged either way.
- Never delete a `v5:` key. They are the forward record.

## Measured before release

| Daily Adaptive Quant job, 11 years of prices | |
|---|---|
| Memory, whole engine | 58 MB idle, 115 MB at the peak |
| Alpaca calls | 10 a day, about half already made for the Balanced ETF fund |
| Database | 21 to 31 writes. Most replace the day before. About 50 KB a day is kept for good |
| Time | About a second, without the network |

## Checked before release

- A database written by 5.0 was opened with 5.1 and run for three more sessions. All 677 dated records were unchanged, both funds kept their full history, and a repeated job did nothing.
- The full daily run on a real TiDB 7.5 server over TLS, and on SQLite. A stale write is refused.
- 270 simulated days in random markets, inside every limit.
- Every engine and site test, and both browser checks, at desktop and phone width.

## Not checked before release

- Adaptive Quant's first live run against Alpaca. The price reader is the one the Balanced ETF fund already uses.
- Memory on Render with every job in one tick. `/health` now reports it.
- The Pentagon source from Render. The site may refuse automated readers. If it does, the Alternative Data page says so and the slower source still works.

## 5.1 follow-up: keep the fund state within one database value

The older fund's working state grows by about 1 MB on a busy day. On TiDB 7.5.6, a value above 6,291,456 bytes is refused (error 8025), so later saves would fail. This was first released as the likely cause of the missing 2026-12-23 close. That was wrong: see the next section.

- Large fund states and journals are now stored in the packed format the engine already used for research audits. A 3.1 MB state becomes 0.2 MB. Nothing is dropped or changed.
- A failed fund close is tried three times an hour until midnight New York time, not three times a day.
- A failure now records the database's error number.
- Undo: 5.1.0 already reads the packed format, so rolling back to `d7339e0` is safe, but large saves would fail again.

## 5.1 follow-up: more than 20 records for one company in a day

The real cause of the missing 2026-12-23 close, named by the system page as `v5:thesis: StopIteration` and reproduced with that day's official records.

The company memory keeps the newest 20 records for each company. On that day 48 arrived for GD and 34 for LMT. When a record MiDAS wanted to buy was not among the 20 kept, freezing its reasons failed and the whole step stopped. The pre-open pass had the same fault.

- Each new thesis now carries its own record, so the frozen reasons no longer depend on the company memory. The values are the same as before.
- No rule, threshold, size or limit changes, so the version stays `thesis-v7`.

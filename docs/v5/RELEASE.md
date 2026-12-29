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

## 5.1 follow-up: sources, market hours and unattended running

No strategy, threshold, size, limit or research rule changes, so every version string stays the same.

- **Award notices.** The keyed search was not answering on 2026-12-24, for a reason only the system page shows, and one failure used to stop it for 12 hours. It now asks again after 3 hours when a site does not respond, which is at most 6 requests a day against a free limit of 10. A refusal or a rate limit is still waited out. GSA's public daily file is read as a second official route. It needs no key.
- **Pentagon announcements.** Not repaired, and not repairable by permitted means today: production logged HTTP 403 for the article pages on 2026-12-23, and the feed holds no contract text. MiDAS now asks once a day instead of every 6 hours, and says why.
- **Market hours.** `v5:sessions` saves the exchange calendar once a day. The site uses it to tell planned orders from today's trades and from a late record.
- **Health.** `/health` names the last saved close of each fund and any failing step. It publishes dates, step names and error classes only.

First run: the daily file adds award notices from the last three days as watched records, first seen at that moment. Later runs read what is new.

Checked: the real scheduler replayed from 2026-12-24 into February 2027 on invented prices, with a short day, three holidays, 4% of requests timing out and one whole evening offline. Every new fill used the opening price of its own day. The two ETF funds caught up the next morning. Alternative Data recorded the lost evening as a gap: its holdings kept earning and no decision was invented.

Not checked: the daily file and the exchange calendar from Render itself, until the first run after release.

Undo: revert the merge. The new keys `v5:sessions` and the daily file's status are ignored by the older version.

## 5.1 follow-up: the older dividend check

After a dividend, adjusted prices change, and the older matching model and market fingerprint are rebuilt only when a second download matches the first. The check also compared the newest session's volume, which is still being counted for hours after the close. On 2026-12-23 production logged "Verification refetch differs from research snapshot" for SPY, QQQ and IWM, and the fingerprint failed that day and the next. The old ETF control fund makes no new decision for an ETF while it is blocked.

The rule is now `verified-vintage-revision-v2`. It ignores three fields of the newest session only: shares traded, trades counted and the volume-weighted average price. Every date, every open, high, low and close, and every field of earlier sessions must still match. Which field differed in production was not logged. The failure was reproduced with growing volume on invented prices.

A rebuilt model starts a new record with no inherited sessions, as before. Old models, decisions and outcomes are kept. The three main funds do not use either model.

Undo: revert the merge. Models rebuilt under v2 stay readable.

## 5.1 follow-up: the database allowance

On 2026-12-28 TiDB Cloud refused every connection from about 7:05 PM ET. Its console showed "Quota exhausted": 59.7M request units used, against 50M free a month. The engine answered the scheduler with HTTP 503, and cron-job.org switched the job off after 26 of them in a row.

The database counts every kilobyte it sends. Every five minutes, 5.x loaded whole working states only to find nothing new. A replayed trading day read 1,151 MB, against 172 MB before 5.0. Each `/v1/overview` call, made by the home page and by the site's `/api/health`, read another 36 MB, before and after 5.0.

- **Idle ticks.** Each v5 job first asks for one small field, the last saved close, and loads its state only when there is work. The same replayed day now reads 129 MB.
- **Overview.** Research rows never change once written. Their packed audit stays in the database, and a row already read is kept compressed in memory, at most 24 MB. A repeat call reads 0.8 MB. The response is byte for byte the same.
- **Scheduler.** When the allowance is used up, the tick answers 200 with `accepted: false`, so the scheduler stays on and work resumes after the reset. `/health` stays 503. Every other storage failure still answers 503.
- **Health.** `storage_reason` names the kind of failure. It never shows the message.

No strategy, threshold, size, limit or learning rule changes, so every version string stays the same. A full trading day replayed with the old and the new code saved the same 1,331 values, apart from clock times.

A replayed outage of three sessions: the first tick afterwards brought Balanced ETF and Adaptive Quant up to date from observed prices, and Alternative Data followed at the next close. All of them recorded the missed sessions as gaps. No decision was invented.

Not checked: the exact share each reader had of the 59.7M, and the exact wording of TiDB Cloud's refusal. After release, `/health` should say `monthly_allowance_used`. If it says `refused`, the scheduler is still answered with 503.

Watch: "Capacity used this month" in the TiDB console, a week after release. Row storage was 2 GiB of 5 GiB free.

Undo: revert the merge. Nothing stored changes.

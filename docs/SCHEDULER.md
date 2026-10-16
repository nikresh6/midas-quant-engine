# Cron-job.org setup for Midas

The website and the Alpaca paper account are already connected. Scheduled research needs a separate credential and cron trigger. Times here are America/Chicago.

1. In Render service Environment add MIDAS_CRON_TOKEN with a long new random secret DIFFERENT from MIDAS_API_TOKEN and MIDAS_DASHBOARD_PASSWORD. Save; Render must redeploy. Never place it in URLs, GitHub or chats.
2. Confirm https://midas-quant-engine.onrender.com/health returns version 0.2.0, status up. Root URL returning 404 is normal.
3. Create a free job at https://cron-job.org. URL https://midas-quant-engine.onrender.com/v1/jobs/tick. Method POST. Custom HTTP header X-Midas-Cron-Token contains the new MIDAS_CRON_TOKEN secret.
4. Set interval every 5 minutes, Mon–Fri, timezone America/Chicago, about 9:00 AM–3:55 PM Central. If custom cron expression is supported: */5 9-15 * * 1-5. Earlier first wake-up can take a minute because Render Free sleeps. No body is necessary.
5. For an immediate first run, temporarily change the job URL to https://midas-quant-engine.onrender.com/v1/jobs/bootstrap and click Run now ONCE. That queues the first real daily backtest even after hours; verify a TiDB job named research:bootstrap:initial was completed. Then change the URL BACK to https://midas-quant-engine.onrender.com/v1/jobs/tick and leave the normal 5-minute weekday schedule on. A second manual bootstrap request does not repeat a completed test.
6. Expected response is HTTP 202 with accepted=true: that means QUEUED, not completed. Open https://midas-quant-engine-git.vercel.app, then Infrastructure > Recent verified runs; verify TiDB contains completed jobs with scored > 0, and the Research lab lists real candidates. A 401 on the cron request means incorrect/missing header, a 404 means Render is running outdated code, and 202 with no jobs may mean outside trading window or database issues.
7. Keep MIDAS_PAPER_ORDERS_ENABLED=false and MIDAS_AUTO_PAPER_ENABLED=false until 60 forward trading sessions are recorded, strategies pass gates, the order-fill reconciler is manually reviewed, and the user expressly authorizes PAPER execution.

Hourly bars use free delayed IEX data, completed only. The 10:30 AM Central daily job selects the daily finalist and runs 10,000 block-bootstrap scenarios. The distinct ChatGPT scheduled task at 5:30 AM Central researches and, when validated/possible, creates code changes on GitHub; it is not a live background AI inside Render.

Render Free is not a guaranteed always-on host. Five-minute scheduled requests trigger real jobs during useful times; repeated pings alone would not make a trading system. If jobs repeatedly show FAILED, inspect Render Logs and ensure the TiDB database named in TIDB_DATABASE actually exists and has table creation privileges.

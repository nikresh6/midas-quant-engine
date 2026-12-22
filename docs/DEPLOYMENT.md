# Midas production environment

> Current hosting: the site runs on Netlify, not Vercel. For the v5 release see [v5/RELEASE.md](v5/RELEASE.md).

Oracle and Google VM instructions are obsolete. The existing project uses Vercel root web/ and Render Free root engine/ with Python build pip install -r requirements.txt, start uvicorn midas.api:app --host 0.0.0.0 --port $PORT.

Vercel Production:
- MIDAS_API_URL=https://midas-quant-engine.onrender.com
- MIDAS_API_TOKEN (private Vercel server-to-Render token)
- MIDAS_DASHBOARD_PASSWORD (separate HTTP Basic Auth password)

Render Environment:
- MIDAS_ENV=production
- TIDB_HOST, TIDB_PORT=4000, TIDB_USER, TIDB_PASSWORD, TIDB_DATABASE
- APCA_API_KEY_ID and APCA_API_SECRET_KEY (paper keys only)
- MIDAS_API_TOKEN (matching Vercel server-side token)
- MIDAS_CRON_TOKEN (SEPARATE secret for cron-job.org header)
- MIDAS_PAPER_ORDERS_ENABLED=false
- MIDAS_AUTO_PAPER_ENABLED=false
- MIDAS_PAPER_CAPITAL_USD=1000 (default)
- MIDAS_PAPER_KILL_SWITCH=false (default)

GET /health confirms liveness only. POST /v1/jobs/tick uses X-Midas-Cron-Token and returns 202 queued. GET /v1/overview and GET /v1/jobs/status use X-Midas-Token from Vercel's private route. Research results, status, evidence, and paper-order logs are in TiDB. A healthy API alone never certifies a completed job or profitable strategy.

Local verification: enter engine/ directory, install requirements.txt and pytest, run PYTHONPATH=. pytest -q. Synthetic fixture data is allowed only in unit tests, never as real results. Credentials exposed during setup should be rotated safely after verifying connections.

# Midas Quant Engine

An evidence-first, research-led quantitative trading system. **This is an early foundation, not an autonomous money-making system.** No fabricated performance, no live-money execution, no GitHub Actions.

## Modules

- **`web/`**: responsive Next.js dashboard deployed to Vercel. Shows verified paper account balances/positions and research results when connected, otherwise explicit setup status.
- **`engine/`**: Python FastAPI private API and independent Oracle worker. Strict Alpaca **paper-only** brokerage adapter.
- **`engine/midas/core.py`**: strategy signals, one-bar position lag to prevent lookahead, turnover costs, train/holdout split, 10,000 moving-block bootstrap simulations, and conservative initial risk allocations.
- **`engine/midas/research.py`**: one deterministic daily strategy family from offline templates. This is *not yet* online discovery or reinforcement learning.
- **`engine/midas/storage.py`**: optional TiDB Cloud MySQL/TLS persistence; local SQLite only for development. Stores summary results, not individual simulation paths.
- **`ops/`**: systemd research worker and API units, no GitHub Actions.

## Setup needed

1. **GitHub:** create a private repo named `midas-quant-engine` with an initial README, then add this source. The GitHub connector currently permits editing existing repos but not creating repos.
2. **Vercel:** connect `web/` to Vercel, set root directory `web`. Initially the app displays a truthful offline/setup state. To connect private data securely, set `MIDAS_API_URL`, `MIDAS_API_TOKEN`, `MIDAS_DASHBOARD_PASSWORD` as server environment variables. Never put credentials in `NEXT_PUBLIC_*` variables.
3. **Alpaca:** create **paper** API credentials and enter them as `APCA_API_KEY_ID` and `APCA_API_SECRET_KEY` in the Oracle worker's private environment, not in code or chat. Stock feed uses free IEX coverage; no consolidated SIP assertion.
4. **TiDB:** create a Starter cluster and configure `TIDB_HOST`, `TIDB_PORT`, `TIDB_USER`, `TIDB_PASSWORD`, `TIDB_DATABASE` in the worker's private environment. Production fails closed if DB config is missing.
5. **Oracle:** provision an Always Free VM (capacity availability not guaranteed), Python virtualenv and TLS reverse proxy or other secure service-to-service channel for `/v1/overview`. Run workers via provided `ops/` units under least-privilege `midas` user. The private API listens only on loopback and must be exposed using authentication and HTTPS before connecting Vercel.

## Local development

```bash
cd engine
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt pytest
PYTHONPATH=. pytest -q
PYTHONPATH=. uvicorn midas.api:app --reload

cd ../web
npm install
npm run dev
```

The Vercel dashboard operates without the backend but clearly labels data unavailable. Nothing executes real-money trades. Paper order placement is also **disabled by default** and no production order placement worker has been wired.

## Limits and honesty

- **Not yet built:** continuous multi-strategy trade execution, regime classifier, agentic online research, reinforcement learning, promotable strategy registry, multi-market order routing, verifiable hourly incremental backtests, production health monitoring, broker reconciler, data quality gates, private user account auth beyond Basic Auth, formal walk-forward folds, and deep stress testing.
- The daily worker currently uses one SPY stock feed and offline rotating seeded research templates. Results are valid *only* for data fetched and tested, and **research-only**.
- The 10,000 bootstrap trials are dependent scenario simulations, not 10,000 independent historical backtests.
- TiDB, Oracle, Alpaca, and Vercel quotas/outages remain external dependencies. Absolutely uninterrupted free compute cannot be guaranteed.
- Never share API keys in chat, source control, or deployment logs.

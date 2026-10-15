# Deployment checklist, first secure paper mode

The source can be reviewed and run locally today. The cloud integrations below require account-side provisioning, and are **not active** until you complete them.

## A. GitHub

1. Create a private repo called `midas-quant-engine` under `nikresh6`, initialized with a README so `main` exists. The GitHub connector can then populate it.
2. Upload/push this repo's source files as the root. Keep `engine`, `web`, `ops`, and `docs` directories intact.
3. Do not enable GitHub Actions. The project contains none.

## B. Alpaca

Create a separate paper trading API key. Set both secret values as environment variables on the Oracle VM only. `engine/midas/alpaca.py` intentionally hardcodes `https://paper-api.alpaca.markets` and refuses live URLs. Keep `MIDAS_PAPER_ORDERS_ENABLED=false` during research validation.

## C. TiDB Cloud

Create a Starter cluster in a region close to Oracle. Create one least-privileged SQL user. Copy its TLS endpoint and credentials into `/etc/midas/engine.env`, not the repository. Engine schema initializes on launch. Only experiment summaries and audit events are written to TiDB.

## D. Oracle Cloud Always Free

Use a VM with a persistent boot volume and inbound firewall open only for TLS. Free capacity and uptime are not guaranteed. Install Python 3.11+ and system packages (including Python venv and CA certificates).

```bash
sudo useradd --system --home /var/lib/midas --shell /usr/sbin/nologin midas
sudo mkdir -p /opt/midas /var/lib/midas /etc/midas
sudo chown -R midas:midas /var/lib/midas
# Place the repository at /opt/midas with code readable by midas
sudo python3 -m venv /opt/midas/venv
sudo /opt/midas/venv/bin/pip install -r /opt/midas/engine/requirements.txt
sudo install -m 600 /dev/null /etc/midas/engine.env
# Edit environment variables in /etc/midas/engine.env with an editor
sudo cp /opt/midas/ops/midas-research.service /etc/systemd/system/
sudo cp /opt/midas/ops/midas-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now midas-api midas-research
sudo systemctl status midas-api midas-research --no-pager
```

The private API binds to `127.0.0.1:8000` and must not be exposed without HTTPS, a reverse proxy, and the server token in private Vercel env. Basic liveness `GET /health` must not be confused with market-data or worker readiness.

## E. Vercel

Create Vercel project from the GitHub repo; set **Root Directory = `web`** and **Framework = Next.js**. Set these server-side variables:

- `MIDAS_API_URL`, public HTTPS base address for your Oracle reverse proxy
- `MIDAS_API_TOKEN`, secret used to authenticate Vercel to the private backend
- `MIDAS_DASHBOARD_PASSWORD`, strong password for dashboard HTTP Basic Auth

This starter serves a truthful setup screen when the engine is not connected. No fake balances or sample P&L.

## F. Validation

1. `PYTHONPATH=engine pytest -q engine/tests` succeeds.
2. Dashboard displays `Setup required` until you configure Oracle API securely.
3. Confirm `GET /health` from Oracle, separately inspect `systemctl` and `journalctl`.
4. Confirm Alpaca paper account values in the dashboard match Alpaca directly.
5. Wait for one complete daily research cycle and compare result to data timestamps.
6. Check that broker orders remain disabled. No real-money execution endpoint exists in this version.

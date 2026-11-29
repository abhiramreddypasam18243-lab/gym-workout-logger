# Deploying Titan to Azure (D-37)

Titan runs on **Azure App Service** (Linux, Python 3.12) with **Azure Database for PostgreSQL
Flexible Server**, both in `indiasouthcentral` (one of the regions the IISc Azure for Students
subscription allows). The Render + Neon deployment keeps running as a second copy; the two have
separate databases.

| Piece | Azure resource | Notes |
|---|---|---|
| Web app | App Service, Python 3.12, `gym-logger-rg` | Oryx installs `requirements.txt` (generated from `backend/pyproject.toml`) on deploy |
| Plan | Linux B1 | Can share an existing plan (`-Plan <resource ID>`); several apps on one plan cost nothing extra |
| Database | PostgreSQL 16 Flexible Server, Burstable B1ms, 32 GB | Azure for Students includes 750 B1ms hours a month for 12 months |
| TLS | `*.azurewebsites.net` certificate | HTTPS only, TLS 1.2+, FTP disabled |

## What happens on start

App Service runs the same sequence as `backend/entrypoint.sh`:

1. `python -m app.init_db`: Alembic migrations to head, idempotent catalogue seed, demo account
   (`DEMO_MODE=true`).
2. `python -m uvicorn app.main:app --port 8000`: API plus the built frontend from `backend/static`.

`/api/health` is the App Service health check.

## Settings (App Service → Configuration)

| Setting | Value |
|---|---|
| `DATABASE_URL` | `postgresql://titanadmin:<password>@<server>.postgres.database.azure.com:5432/gymlogger?sslmode=require` (set once, never committed) |
| `SESSION_SECRET` | 48 random bytes, generated on the first deploy and then kept |
| `ENVIRONMENT` | `production` (the app refuses weak secrets, AC-12) |
| `ALLOWED_ORIGIN` | `https://<app>.azurewebsites.net` |
| `TRUSTED_PROXY_IP` | `*` (App Service's front end is the only ingress and sets `X-Forwarded-For`) |
| `DEMO_MODE` | `true` |

## Database network access

The server has no "allow all Azure services" rule. `deploy/azure.ps1` adds one firewall rule per
outbound IP address of the web app, and re-syncs them on every deploy (the addresses can change
if the plan moves to another tier). Connections use TLS (`sslmode=require`).

## Commands

First deploy (creates the web app, sets the settings above, opens the firewall, uploads):

```powershell
.\deploy\azure.ps1 -PgServer <server> -Plan <plan resource ID> `
  -DatabaseUrl "postgresql://titanadmin:<password>@<server>.postgres.database.azure.com:5432/gymlogger?sslmode=require"
```

Redeploy after merging changes (rebuild `backend/static` first if the frontend changed):

```powershell
.\deploy\azure.ps1
```

The script saves the app name, plan and server in `deploy/.azure-app.json` (gitignored, no
secrets). Logs: `az webapp log tail --name <app> --resource-group gym-logger-rg`.

# ProspectFlow

B2B sales automation: describe your ideal customer, build and verify a lead list, run multi-step outreach,
sort replies and move deals to close. Multi-tenant, with PostgreSQL row level security.

## Run it on Windows

Needs Python (any recent version, to bootstrap `uv`) and Node 22. PostgreSQL is downloaded as an npm package,
so no database install or Docker is required.

Double-click `setup.bat` once, then `run.bat` whenever you want the app. The same steps from a terminal:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1   # once
powershell -ExecutionPolicy Bypass -File scripts\start.ps1   # database, API, worker, web
powershell -ExecutionPolicy Bypass -File scripts\stop.ps1
```

Open http://localhost:5173. To get a filled demo workspace (all records are synthetic):

```powershell
cd backend
.venv\Scripts\python.exe manage.py seed_demo demo@prospectflow.test --create-login
```

The generated password is written to `backend/var/demo-login.txt`. To open the platform admin console for a
user, run `manage.py make_staff <email>`.

## Layout

| Path | What is in it |
|---|---|
| `backend/apps/` | One Django app per module (tenancy, icp, leads, enrichment, campaigns, sending, inbox, crm, ...) |
| `backend/shared/` | RLS context, permissions, encryption, outbox, scheduler, cache, rate limits, SSRF-safe fetcher |
| `frontend/src/features/` | One folder per screen group; `features/README.md` explains the route registry |
| `infra/` | Portable PostgreSQL, nginx, Prometheus, commit script |
| `docs/` | Engineering contracts, frontend blueprint (screens, licences), decision log |
| `logs/` | `app.log`, `errors.log`, `security.log`, `worker.log` (secrets redacted) |

## Checks

```powershell
cd backend; .venv\Scripts\python.exe -m pytest -q
cd frontend; npm run lint; npm run typecheck; npm test; npm run build
```

The API schema is served at `/api/v1/openapi.json`; health at `/healthz` and `/readyz`; metrics at `/metrics`.

## Email and external providers

Email goes to a sandbox transport unless `EMAIL_LIVE_SENDING=1` **and** the recipient is in `EMAIL_ALLOWLIST`.
Enrichment uses labelled sandbox providers until a workspace adds its own provider keys.

The SMTP/IMAP, Gmail, Microsoft Graph, Twilio, DNS, Apollo/Hunter/PDL, LLM, HubSpot and webhook adapters have
not been run against the real services, because no credentials were available. Verify each one with a test
account before relying on it.

## Staging and production

`docker-compose.yml` runs the stack with PostgreSQL, Redis, Celery, nginx and Prometheus. Copy `.env.example`
to `.env` and fill it in first, including `SMTP_HOST` (without it, sign-up and invitation emails are only
written to files). The compose stack has not been built on this machine (Docker is not installed).

Third-party licences: `THIRD_PARTY_NOTICES.md`.

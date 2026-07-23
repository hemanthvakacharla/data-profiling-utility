# Data Profiling Utility

An enterprise web application to securely connect to Microsoft SQL Server / Fabric SQL endpoints with **Microsoft Entra ID MFA**, discover databases/schemas/objects, and (in later phases) run PHI/PII and data-quality profiling. All operations are logged through **LamLog**, the mandatory centralized logging component.

Branding: the **Lam** logo (`web/public/lam_logo.png`) is the product logo. **LamLog** is the logging component — a separate concept from the logo.

> **Status: Phases 1–6 working end-to-end.** Enterprise shell, Entra MFA sign-in (+ dev bypass), SQL connection + Test Connection, database/schema/object discovery, **profiling run with real progress, and a results dashboard with PHI/PII findings + cross-column risk** — all traced through LamLog. A **demo data source** runs the whole flow with no SQL Server. Deferred: run comparison, exports beyond JSON, settings, and full-depth Help Center (see Limitations).

Data sources: **SQL Server / Fabric** (real, needs ODBC Driver 18 + Entra) and **demo** (in-memory synthetic, zero infrastructure). The profiling engine is reused unchanged for both.

## Architecture

```
data-profiling-utility/
├── api/                     FastAPI backend
│   └── dpu/
│       ├── lamlog/          LamLog component (contract, redaction, SQLite store, logger)
│       ├── auth/            Entra MFA (Auth Code + PKCE), session, dev bypass
│       ├── connections/     Test Connection (reuses standalone FabricSqlConnection)
│       ├── discovery/       databases / schemas / objects (reuses MetadataDiscovery)
│       ├── web/             envelope, error taxonomy, deps, routers
│       ├── config.py        env-driven settings
│       └── app.py           app factory: correlation IDs, security headers, error envelope
└── web/                     React 19 + Vite + Tailwind v4 frontend
```

The **profiling engine is reused** from `../standalone-phi-pii-profiler` (installed as a dependency): connection + query guard, metadata discovery, safe sampling, PHI/PII detection, scoring, and safe-logging redaction — all already unit-tested there.

## Run it — one command (recommended)

The simplest, most reliable way: builds the UI and serves the **whole app (API + React) as one process on one port**. No separate dev server, no proxy, no second terminal.

```bash
cd data-profiling-utility
./run.sh
```

Wait for `Open -> http://localhost:8000`, then open **http://localhost:8000** and click **Developer sign-in** (no Entra tenant needed in dev). Press Ctrl+C to stop. Prereqs: Python 3.11+, Node 18+.

### Try it with zero infrastructure (demo data)
No SQL Server or ODBC driver required. After signing in:
1. **New Connection** → click **"Load demo environment (no SQL Server needed)"**.
2. **Databases** → pick `CustomerAnalytics` or `HealthClaims`.
3. **Objects** → select a table → **Configure Profiling →**.
4. Set sample rows / threshold → **Run Profiling** → watch real progress → **Results**.

You'll see live PHI/PII findings (SSN, email, MRN, NPI, diagnosis, …) with confidence, risk, masked evidence, and cross-column quasi-identifier findings — all produced by the real detection engine on in-memory synthetic data. False-positive traps (e.g. a 9-digit `order_number`) correctly stay unconfirmed.

### Two-process dev mode (hot reload, optional)
Only if you want frontend hot-reload while editing. Needs **two terminals, both left running**.

macOS / Linux:
```bash
# terminal 1 — backend
cd api && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt && pip install -e ../../standalone-phi-pii-profiler
uvicorn dpu.app:create_app --factory --reload --port 8000
# terminal 2 — frontend (Vite dev server + /api proxy to :8000)
cd web && npm install && npm run dev      # http://localhost:5173
```

Windows (PowerShell):
```powershell
# terminal 1 — backend
cd api ; python -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt ; pip install -e ..\..\standalone-phi-pii-profiler
python -m uvicorn dpu.app:create_app --factory --reload --port 8000
# terminal 2 — frontend
cd web ; npm install ; npm run dev
```

For real MFA instead of dev sign-in, set the `DPU_ENTRA_*` vars (below) and use **Sign in with Microsoft**.

## Tests
```bash
# macOS/Linux
cd api && source .venv/bin/activate && python -m pytest -q          # 48 tests
# Windows (PowerShell)
cd api ; .\.venv\Scripts\Activate.ps1 ; python -m pytest -q
```
Covers LamLog (structured events, correlation/run propagation, redaction, safe failure), auth (dev-login, session, 401 guards, prod bypass-block), connection test (success + safe failure), discovery (databases/objects with a fake connection), correlation-ID tracing, and no-secrets-in-logs.

## Environment variables
See `api/.env.example`. Key ones: `DPU_ENVIRONMENT`, `DPU_SESSION_SECRET`, `DPU_CORS_ORIGINS`, `DPU_ENTRA_TENANT_ID` / `DPU_ENTRA_CLIENT_ID` / `DPU_ENTRA_CLIENT_SECRET` / `DPU_ENTRA_REDIRECT_URI` / `DPU_ENTRA_SCOPES`, `DPU_DEV_AUTH_ENABLED` (must be false in prod — enforced at startup), `DPU_SQL_AUTH_ENABLED` (default false), `DPU_LAMLOG_DB_PATH`.

### Entra app registration (for real MFA)
Register a single-page/web app in Microsoft Entra ID, add redirect URI `http://localhost:5173/auth/callback`, enable Auth Code + PKCE, and set `DPU_ENTRA_TENANT_ID`/`DPU_ENTRA_CLIENT_ID`. A client secret is optional (public PKCE client if omitted).

## Security model
- **No passwords/tokens stored or logged.** The session cookie holds only non-secret identity (signed, expiring, httponly). Entra tokens are used to exchange the code and then discarded.
- **LamLog redaction** drops forbidden keys and scrubs sensitive shapes from every event (Sections 10.5/10.7).
- **Consistent envelope** `{success,data,error,correlationId}` with a typed error taxonomy; safe error messages only (no stack traces / connection strings to the client).
- **Read-only, guarded SQL** via the reused query guard (no `SELECT *`, no DDL/DML, validated bracket-quoted identifiers).
- **RBAC hooks** (`require_user` / `require_role`), security headers, CORS pinned to configured origins, dev-auth blocked in prod.

## Limitations (honest)
- **Not exercised against live infra here:** SQL connection needs ODBC Driver 18; Entra MFA needs a real tenant/app registration. Both are built to spec and tested with injected fakes; the dev-auth bypass enables the vertical flow without a tenant.
- **Later phases not yet built:** profiling configuration wizard, run execution + real-time progress, results dashboard + PHI/PII review UI, run history/compare, exports, settings, and the full-depth Help Center. LamLog already defines the events these will emit.
- The LamLog store is single-node SQLite (fine for one API instance); a shared/remote sink is a later concern.

## Docs
- `docs/01-repository-assessment.md` — what existed, what was reused/built, premise corrections.
- `docs/02-lamlog-integration.md` — LamLog architecture, fields, security, correlation model.

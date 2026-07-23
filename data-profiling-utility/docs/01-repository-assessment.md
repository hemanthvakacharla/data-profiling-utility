# Repository Assessment — Data Profiling Utility

> Mandated by the master prompt (Sections 3 & 10.1): inspect before coding, reuse before rebuilding, separate verified findings from assumptions.

## What the workspace actually contained (verified)

Three unrelated codebases were present — **none was the enterprise app the prompt describes**:

| Codebase | What it is | Relevance |
|---|---|---|
| `dataprofiler/` | Capital One OSS pandas library | Not web-relevant |
| `data-profiler-main/` (VQ8) | React 19 + **Vite** + FastAPI CSV-upload profiler (VisiQuate) | Frontend toolchain + `audit.py` redaction pattern reused as reference; **no auth; profiles uploaded CSVs, not SQL** |
| `standalone-phi-pii-profiler/` | Rule-based PHI/PII CLI (built earlier) | **Reused as the engine library**: Entra token auth, Fabric SQL connection + query guard, metadata discovery, safe sampling, PHI/PII detection + scoring, safe logging; ships the Lam logo |

## Premise corrections (verified, and how we handled them)

1. **LamLog did not exist** — 0 occurrences across the whole workspace. The prompt says "reuse/extend the existing LamLog." There was nothing to extend, so **LamLog was created new** as a first-class component (`api/dpu/lamlog/`), named exactly `LamLog` everywhere, seeded by the existing redaction patterns in `standalone-phi-pii-profiler/.../safe_logging.py` and VQ8's `audit.py` (hash/metadata-only) approach. No competing logging framework was introduced.
2. **The Lam logo is real** — `lam_logo.png` (Lam Research corporate mark, 148×148). Reused as the product logo.
3. **No web authentication existed** — VQ8 had zero auth. The browser **Entra MFA (Auth Code + PKCE)** flow is net-new (`api/dpu/auth/`), built over the standalone engine's `azure-identity` foundation.
4. **Data-source mismatch** — VQ8 profiles uploaded CSVs; the prompt requires **connect → discover DB/schema/objects → profile**. That capability lives in the standalone engine, so the app wraps that engine, not VQ8's upload flow. (Confirmed with the user before building.)

## Feature mapping

| Category | Items |
|---|---|
| **Reused as-is** | PHI/PII detection + scoring, validators, `MetadataDiscovery`, `SafeSampler`, query guard, `FabricSqlConnection`, safe-logging redaction (standalone engine); VQ8's Tailwind-v4 + Vite config as the frontend baseline; the Lam logo |
| **Built new (this slice)** | LamLog (component + store + UI API), FastAPI web layer (envelope, correlation IDs, error taxonomy, security headers), Entra MFA + session + dev bypass, connection-test service, database/schema/object discovery API, React enterprise shell + sign-in + connection + explorer + LamLog viewer |
| **Deferred (later phases)** | Profiling wizard + execution/monitoring, results dashboard + PHI/PII review UI, run history/compare, settings, exports, full Help Center depth |
| **Problematic (not inherited)** | VQ8's no-auth / synchronous-DoS / uncapped-upload posture — this app is auth-gated, read-only-by-guard, and connection-scoped |

## Decisions taken (confirmed with the user)

- **Data source:** SQL Server / Fabric (reuse standalone engine).
- **Frontend stack:** evolve VQ8's React + Vite (no Next.js migration).
- **First delivery:** a working vertical slice — shell + MFA + connect + discovery — wired to the real backend + LamLog, with tests. (Delivered.)

## Assumptions

- Live SQL (needs ODBC Driver 18) and live Entra (needs a tenant/app registration) cannot be exercised in this environment; both are built to spec and unit-tested with injected fakes. A dev-auth bypass (env-gated, blocked in prod) makes the vertical flow demoable without a tenant.

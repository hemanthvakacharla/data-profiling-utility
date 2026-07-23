# LamLog Integration Map

> LamLog is the **mandatory centralized logging component** for the Data Profiling Utility. It is a new first-class component (nothing named LamLog existed before). It is **not** the Lam logo — that is a separate branding asset.

## Architecture

```
api/dpu/lamlog/
├── contract.py    LamLogEvent (all required fields), LogLevel, EventType catalog, FORBIDDEN_KEYS
├── redaction.py   scrub_text / sanitize_mapping / safe_error — enforces Section 10.5
├── store.py       SQLiteStore — queryable persistence + dashboard aggregates
├── logger.py      LamLog — emit(), correlation/run context (contextvars), safe-failure buffering
└── __init__.py    public API
```

## Log levels
`DEBUG · INFORMATION · WARNING · ERROR · CRITICAL` (Section 10.8).

## Required fields (Section 10.4)
Every event carries, where applicable: `timestamp_utc` (UTC ISO-8601), `level`, `event_type`, `operation`, `app_name`, `app_version`, `environment`, `correlation_id`, `request_id`, `session_id`, `run_id`, `parent_operation_id`, `user_id`, `user_role`, `auth_method`, `server`, `database`, `db_schema`, `object_type`, `object_name`, `phase`, `duration_ms`, `status`, `error_category`, `error_code`, `error_message_safe`, `retry_count`, `records_evaluated`, `objects_completed`, `objects_failed`, `objects_skipped`, plus a sanitized `extra` map.

## Security (Section 10.5) — enforced in code
- **Two-layer redaction:** forbidden keys (`password`, `access_token`, `refresh_token`, `client_secret`, `authorization`, `connection_string`, `raw_value`, …) are dropped; free text is scrubbed of tokens, SSNs, emails, cards, phones, and `Server=`/`pwd=` fragments.
- Exceptions pass through `safe_error()` before storage — category + sanitized message only, never stack traces or secrets.
- Verified by tests (`test_lamlog.py`, `test_api.py::test_no_tokens_or_secrets_in_lamlog`).

## Correlation & run tracking (Section 10.6)
- A correlation ID is assigned per request by middleware (reusing an inbound `X-Correlation-ID` or generating `corr-…`), echoed in the response header and envelope, and attached to every LamLog event for that request.
- `LamLog.bind(...)` propagates correlation/run/user via `contextvars`; routers also pass `correlation_id` explicitly, so traceability holds even across async boundaries.
- Run IDs (`run-…`) are generated for profiling operations (used by later phases) and stored on every related event.

## Failure handling (Section 10.7)
- A store write failure never raises into the request: the event is buffered in-memory and `available` flips to false; buffered events flush on the next successful write.
- `LamLog.status()` returns the exact string **"LamLog is currently unavailable"** when down, surfaced by `/api/healthz` and the LamLog UI.

## Where LamLog is integrated (this slice)
Application lifecycle (start/stop), authentication (sign-in initiated, MFA initiated, auth succeeded/failed, denied, sign-out, authorization denied), connection (server selected, test initiated/succeeded/failed), discovery (database + schema/object discovery started/completed/failed), and all unhandled API errors — every one carries the request's correlation ID.

## LamLog UI + dashboard
- `GET /api/lamlog` — permission-controlled (auth required) filtered search (level, event type, correlation/run ID, server, database, status, free-text, time range, pagination).
- `GET /api/lamlog/summary` — error/warning counts, by-level breakdown, top error categories, availability — for the home dashboard panel.

## Deferred (later phases)
Retry/backoff to a remote sink, role-scoped log visibility beyond auth-gating, retention jobs, and profiling-run event coverage (run created/started/table+column/PHI-PII/completed) once the profiling engine is wired into the web app.

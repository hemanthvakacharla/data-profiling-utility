"""Connection test service. Uses a connection (real or fake) to verify access.
Returns only safe fields — never tokens, passwords, or raw connection strings."""

from __future__ import annotations

import time

from ..lamlog import EventType, LamLog, safe_error
from .factory import ConnectionLike
from .models import ConnectionRequest, TestConnectionResult

_GUIDANCE = {
    "timeout": "The server did not respond in time. Check the server name, network route, "
               "and firewall rules, then retry.",
    "auth": "Authentication failed. Confirm you completed MFA and have access to this server.",
    "generic": "The connection could not be established. Verify the server name and your "
               "permissions, then retry. Share the correlation ID with support if it persists.",
}


def test_connection(
    conn: ConnectionLike,
    req: ConnectionRequest,
    lamlog: LamLog,
    correlation_id: str,
    user_id: str | None = None,
) -> TestConnectionResult:
    lamlog.info(EventType.CONNECTION_TEST_INITIATED, "test-connection",
                correlation_id=correlation_id, server=req.server, user_id=user_id,
                auth_method=req.auth_mode)
    started = time.perf_counter()
    try:
        # NOTE: `identity` is a reserved T-SQL keyword — it MUST be bracket-quoted
        # as an alias or SQL Server raises "Incorrect syntax near the keyword
        # 'identity' (156)". Brackets are allowed by query_guard.assert_safe_query.
        rows = conn.execute_query("SELECT @@VERSION AS version, SUSER_SNAME() AS [identity]")
        latency = int((time.perf_counter() - started) * 1000)
        version = str(rows[0].get("version", "")).splitlines()[0] if rows else None
        identity = rows[0].get("identity") if rows else None
        lamlog.info(EventType.CONNECTION_TEST_SUCCEEDED, "test-connection",
                    correlation_id=correlation_id, server=req.server, status="success",
                    duration_ms=latency, user_id=user_id)
        return TestConnectionResult(
            status="succeeded", server=req.server, authenticated_identity=identity,
            latency_ms=latency, server_version=version,
            encryption="required" if req.encrypt else "optional",
            correlation_id=correlation_id,
        )
    except Exception as exc:
        category, _ = safe_error(exc)
        bucket = "timeout" if "timeout" in category.lower() else (
            "auth" if "auth" in category.lower() else "generic")
        from ..web.envelope import ErrorCode

        code = (ErrorCode.CONNECTION_TIMEOUT if bucket == "timeout" else ErrorCode.CONNECTION_FAILED)
        lamlog.error(EventType.CONNECTION_TEST_FAILED, "test-connection", error=exc,
                     correlation_id=correlation_id, server=req.server, status="failed",
                     error_code=code.value, user_id=user_id)
        return TestConnectionResult(
            status="failed", server=req.server, error_category=category,
            error_code=code.value, guidance=_GUIDANCE[bucket], correlation_id=correlation_id,
        )
    finally:
        try:
            conn.close()
        except Exception:
            pass

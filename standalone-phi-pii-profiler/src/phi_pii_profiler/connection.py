"""Fabric SQL connection via ODBC Driver 18 + Entra access token. All queries
pass the query guard. pyodbc is imported lazily so offline use/tests don't need it."""

from __future__ import annotations

from typing import Any

from .authentication import SQL_COPT_SS_ACCESS_TOKEN, AccessToken, acquire_token
from .config import AppConfig
from .exceptions import ConnectionError_, QueryTimeoutError
from .query_guard import assert_safe_query
from .safe_logging import get_logger, redact

_logger = get_logger(__name__)
_MAX_RETRIES = 2


class FabricSqlConnection:
    def __init__(self, config: AppConfig, token: AccessToken | None = None):
        self.config = config
        self._token = token
        self._conn: Any = None

    def _build_connection_string(self, driver: str | None = None) -> str:
        c = self.config.connection
        return (
            f"Driver={{{driver or c.driver}}};"
            f"Server={c.server};"
            f"Database={c.database};"
            "Encrypt=yes;"
            "TrustServerCertificate=no;"
            f"Connection Timeout={c.connection_timeout_seconds};"
        )

    def resolve_driver(self, available: list[str]) -> str:
        """Pick an ODBC driver that is actually installed.

        Machines vary (some ship Driver 17, some 18), so honour the configured
        driver when present and otherwise fall back to the newest installed
        SQL Server driver instead of failing with an opaque connection error.
        """
        configured = self.config.connection.driver
        if configured in available:
            return configured
        for candidate in (
            "ODBC Driver 18 for SQL Server",
            "ODBC Driver 17 for SQL Server",
            "SQL Server",
        ):
            if candidate in available:
                _logger.warning(
                    "Configured ODBC driver %r is not installed; using %r instead",
                    configured, candidate,
                )
                return candidate
        return configured  # nothing suitable found; let the driver error surface

    def connect(self) -> None:
        try:
            import pyodbc
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise ConnectionError_(
                "pyodbc is not installed, or no Microsoft ODBC Driver for SQL Server is available"
            ) from exc

        if self._token is None:
            self._token = acquire_token(self.config.authentication)

        try:
            driver = self.resolve_driver(list(pyodbc.drivers()))
        except Exception:  # pragma: no cover - defensive
            driver = self.config.connection.driver

        attrs = {SQL_COPT_SS_ACCESS_TOKEN: self._token.as_odbc_struct()}
        last_exc: Exception | None = None
        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                _logger.info("Connecting to Fabric SQL endpoint (attempt %d)", attempt)
                self._conn = pyodbc.connect(
                    self._build_connection_string(driver),
                    attrs_before=attrs,
                    timeout=self.config.connection.connection_timeout_seconds,
                )
                self._conn.timeout = self.config.connection.query_timeout_seconds
                return
            except Exception as exc:  # pragma: no cover - network dependent
                last_exc = exc
                # Include the driver's message (redacted) — without it these
                # failures are undebuggable. redact() strips tokens/passwords.
                _logger.warning(
                    "Connection attempt %d failed (%s): %s",
                    attempt, type(exc).__name__, redact(str(exc)),
                )
        raise ConnectionError_(
            f"could not connect after {_MAX_RETRIES} attempts "
            f"({type(last_exc).__name__}: {redact(str(last_exc))})"
        )

    def test_connection(self) -> bool:
        if self._conn is None:
            self.connect()
        rows = self.execute_query("SELECT 1 AS ok")
        return bool(rows and rows[0].get("ok") == 1)

    def execute_query(
        self, query: str, parameters: tuple[Any, ...] | None = None
    ) -> list[dict[str, Any]]:
        assert_safe_query(query)  # hard gate on every query
        if self._conn is None:
            self.connect()
        if self.config.security.log_sql_queries:
            _logger.info("Executing query: %s", query)
        cursor = self._conn.cursor()
        try:
            cursor.execute(query, parameters or ())
            columns = [d[0] for d in cursor.description] if cursor.description else []
            return [dict(zip(columns, row, strict=False)) for row in cursor.fetchall()]
        except Exception as exc:  # pragma: no cover - db dependent
            name = type(exc).__name__
            detail = redact(str(exc))
            _logger.warning("Query execution failed (%s): %s", name, detail)
            if "timeout" in name.lower():
                raise QueryTimeoutError("query exceeded the configured timeout") from exc
            raise ConnectionError_(f"query failed ({name}): {detail}") from exc
        finally:
            cursor.close()

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None

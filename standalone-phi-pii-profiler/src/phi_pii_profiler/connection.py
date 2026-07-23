"""Fabric SQL connection via ODBC Driver 18 + Entra access token. All queries
pass the query guard. pyodbc is imported lazily so offline use/tests don't need it."""

from __future__ import annotations

from typing import Any

from .authentication import SQL_COPT_SS_ACCESS_TOKEN, AccessToken, acquire_token
from .config import AppConfig
from .exceptions import ConnectionError_, QueryTimeoutError
from .query_guard import assert_safe_query
from .safe_logging import get_logger

_logger = get_logger(__name__)
_MAX_RETRIES = 2


class FabricSqlConnection:
    def __init__(self, config: AppConfig, token: AccessToken | None = None):
        self.config = config
        self._token = token
        self._conn: Any = None

    def _build_connection_string(self) -> str:
        c = self.config.connection
        return (
            f"Driver={{{c.driver}}};"
            f"Server={c.server};"
            f"Database={c.database};"
            "Encrypt=yes;"
            "TrustServerCertificate=no;"
            f"Connection Timeout={c.connection_timeout_seconds};"
        )

    def connect(self) -> None:
        try:
            import pyodbc
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise ConnectionError_(
                "pyodbc / ODBC Driver 18 for SQL Server not available"
            ) from exc

        if self._token is None:
            self._token = acquire_token(self.config.authentication)

        attrs = {SQL_COPT_SS_ACCESS_TOKEN: self._token.as_odbc_struct()}
        last_exc: Exception | None = None
        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                _logger.info("Connecting to Fabric SQL endpoint (attempt %d)", attempt)
                self._conn = pyodbc.connect(
                    self._build_connection_string(),
                    attrs_before=attrs,
                    timeout=self.config.connection.connection_timeout_seconds,
                )
                self._conn.timeout = self.config.connection.query_timeout_seconds
                return
            except Exception as exc:  # pragma: no cover - network dependent
                last_exc = exc
                _logger.warning("Connection attempt %d failed (%s)", attempt, type(exc).__name__)
        raise ConnectionError_(
            f"could not connect after {_MAX_RETRIES} attempts ({type(last_exc).__name__})"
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
            if "timeout" in name.lower():
                raise QueryTimeoutError("query exceeded the configured timeout") from exc
            raise ConnectionError_(f"query failed ({name})") from exc
        finally:
            cursor.close()

    def close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None

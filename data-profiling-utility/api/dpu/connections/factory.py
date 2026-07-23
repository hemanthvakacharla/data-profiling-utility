"""Builds a SQL connection by reusing the standalone engine's FabricSqlConnection
(query guard + ODBC + Entra token). Injectable so tests supply a fake connection."""

from __future__ import annotations

from typing import Any, Protocol

from ..config import Settings
from .models import ConnectionRequest


class ConnectionLike(Protocol):
    def execute_query(self, query: str, parameters: tuple[Any, ...] | None = None
                      ) -> list[dict[str, Any]]: ...
    def close(self) -> None: ...


def default_connection_factory(req: ConnectionRequest, settings: Settings) -> ConnectionLike:
    """Factory. Returns the in-memory DemoConnection for server 'demo' (or when
    DPU_DEMO_MODE is on) so the app runs with no SQL Server; otherwise reuses the
    tested standalone FabricSqlConnection (needs ODBC Driver 18 + an Entra token)."""
    if getattr(settings, "demo_mode", False) or req.server.strip().lower() == "demo":
        from ..demo.connection import DemoConnection

        return DemoConnection(req.database)

    from phi_pii_profiler.config import AppConfig  # standalone engine (installed dep)
    from phi_pii_profiler.connection import FabricSqlConnection

    if req.auth_mode == "sql_login" and not settings.sql_auth_enabled:
        from ..web.envelope import ApiError, ErrorCode

        raise ApiError(ErrorCode.AUTHORIZATION_FAILED, "SQL authentication is disabled")

    cfg = AppConfig()
    cfg.connection.server = req.server
    cfg.connection.database = req.database or "master"
    cfg.connection.connection_timeout_seconds = req.connection_timeout
    # standalone auth modes: interactive_browser | azure_cli
    cfg.authentication.mode = (
        "azure_cli" if req.auth_mode == "managed_identity" else "interactive_browser"
    )
    return FabricSqlConnection(cfg)

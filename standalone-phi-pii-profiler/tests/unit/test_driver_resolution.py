"""ODBC driver resolution: work on machines that ship Driver 17 or 18, and keep
connection errors detailed-but-redacted (regression from a real Windows run)."""

from __future__ import annotations

import pytest

from phi_pii_profiler.config import load_config
from phi_pii_profiler.connection import FabricSqlConnection


@pytest.fixture
def conn() -> FabricSqlConnection:
    cfg = load_config(overrides={"connection": {"server": "s", "database": "d"}})
    return FabricSqlConnection(cfg)


def test_configured_driver_used_when_installed(conn: FabricSqlConnection) -> None:
    configured = conn.config.connection.driver
    assert conn.resolve_driver([configured, "SQL Server"]) == configured


def test_falls_back_to_driver_17_when_18_missing(conn: FabricSqlConnection) -> None:
    """A machine with only Driver 17 must still connect."""
    conn.config.connection.driver = "ODBC Driver 18 for SQL Server"
    assert conn.resolve_driver(["ODBC Driver 17 for SQL Server"]) == \
        "ODBC Driver 17 for SQL Server"


def test_prefers_18_over_17_when_both_present(conn: FabricSqlConnection) -> None:
    conn.config.connection.driver = "Nonexistent Driver"
    available = ["SQL Server", "ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server"]
    assert conn.resolve_driver(available) == "ODBC Driver 18 for SQL Server"


def test_falls_back_to_legacy_sql_server_driver(conn: FabricSqlConnection) -> None:
    conn.config.connection.driver = "Nonexistent Driver"
    assert conn.resolve_driver(["SQL Server"]) == "SQL Server"


def test_returns_configured_when_nothing_suitable(conn: FabricSqlConnection) -> None:
    conn.config.connection.driver = "Nonexistent Driver"
    assert conn.resolve_driver([]) == "Nonexistent Driver"


def test_resolved_driver_lands_in_connection_string(conn: FabricSqlConnection) -> None:
    cs = conn._build_connection_string("ODBC Driver 17 for SQL Server")
    assert "Driver={ODBC Driver 17 for SQL Server};" in cs
    assert "Encrypt=yes" in cs


def test_connection_string_defaults_to_configured_driver(conn: FabricSqlConnection) -> None:
    cs = conn._build_connection_string()
    assert f"Driver={{{conn.config.connection.driver}}};" in cs


def test_error_detail_is_redacted() -> None:
    """Detail must be present for debugging, but never leak secrets."""
    from phi_pii_profiler.safe_logging import redact

    raw = "login failed for user a@b.com with pwd=Secret123"
    out = redact(raw)
    assert "Secret123" not in out
    assert "a@b.com" not in out
    assert "login failed" in out  # the useful part survives

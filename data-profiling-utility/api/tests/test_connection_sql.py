"""Regression: the Test Connection query must be valid T-SQL.

`identity` is a reserved keyword; using it as a bare alias made real SQL Server
fail with "Incorrect syntax near the keyword 'identity' (156)". Found on a live
Windows/Fabric run — locked in here."""

from __future__ import annotations

import pytest

from dpu.connections.models import ConnectionRequest
# aliased: an imported name starting with "test_" would be collected as a test
from dpu.connections.service import test_connection as run_connection_test
from dpu.lamlog import LamLog, SQLiteStore


class RecordingConnection:
    def __init__(self):
        self.queries: list[str] = []

    def execute_query(self, query, parameters=None):
        self.queries.append(query)
        return [{"version": "Microsoft SQL Server 2022", "identity": "user@corp"}]

    def close(self):
        pass


@pytest.fixture
def lamlog() -> LamLog:
    return LamLog(SQLiteStore(":memory:"), environment="test")


def test_identity_alias_is_bracket_quoted(lamlog: LamLog) -> None:
    conn = RecordingConnection()
    run_connection_test(conn, ConnectionRequest(server="s"), lamlog, "corr-1")
    sql = conn.queries[0]
    assert "AS [identity]" in sql, "reserved keyword must be bracket-quoted"
    assert "AS identity" not in sql.replace("AS [identity]", "")


def test_validation_query_passes_the_query_guard(lamlog: LamLog) -> None:
    """Bracket quoting must not trip the read-only SQL guard."""
    from phi_pii_profiler.query_guard import assert_safe_query

    conn = RecordingConnection()
    run_connection_test(conn, ConnectionRequest(server="s"), lamlog, "corr-1")
    assert_safe_query(conn.queries[0])  # raises if unsafe


def test_identity_still_read_from_result(lamlog: LamLog) -> None:
    result = run_connection_test(RecordingConnection(), ConnectionRequest(server="s"),
                             lamlog, "corr-1")
    assert result.status == "succeeded"
    assert result.authenticated_identity == "user@corp"
    assert result.server_version.startswith("Microsoft SQL Server")

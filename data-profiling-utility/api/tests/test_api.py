"""API vertical-slice tests: envelope, correlation IDs, auth, connection test,
discovery — all with a fake SQL connection (no live DB) and LamLog assertions."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from dpu.app import create_app
from dpu.config import Settings
from dpu.lamlog import LamLog, SQLiteStore


class FakeConnection:
    """Duck-typed stand-in for FabricSqlConnection."""

    def __init__(self, mode: str = "ok"):
        self.mode = mode
        self.closed = False

    def execute_query(self, query, parameters=None):
        if self.mode == "boom":
            raise RuntimeError("connect failed for pwd=Secret1 on Server=sql-prod;")
        if "@@VERSION" in query:
            return [{"version": "Microsoft SQL Server 2022\nDetails", "identity": "dev@lam"}]
        if "sys.databases" in query:
            return [{"name": "CustomerAnalytics", "status": "ONLINE", "read_only": 0},
                    {"name": "Sales", "status": "ONLINE", "read_only": 1}]
        if "INFORMATION_SCHEMA.COLUMNS" in query:
            return [
                {"schema_name": "dbo", "table_name": "member", "object_type": "BASE TABLE",
                 "column_name": "email", "ordinal_position": 1, "data_type": "nvarchar",
                 "max_length": 255, "precision": None, "scale": None, "is_nullable": "YES"},
                {"schema_name": "dbo", "table_name": "member", "object_type": "BASE TABLE",
                 "column_name": "ssn", "ordinal_position": 2, "data_type": "nvarchar",
                 "max_length": 11, "precision": None, "scale": None, "is_nullable": "YES"},
            ]
        if "sys.partitions" in query:
            return [{"schema_name": "dbo", "table_name": "member", "row_count": 100}]
        return []

    def close(self):
        self.closed = True


@pytest.fixture
def client(monkeypatch) -> TestClient:
    settings = Settings(environment="test", dev_auth_enabled=True,
                        session_secret="test-secret", lamlog_db_path=":memory:")
    lamlog = LamLog(SQLiteStore(":memory:"), environment="test")
    app = create_app(settings, lamlog)
    app.state.connection_factory = lambda req, s: FakeConnection(
        "boom" if req.server == "bad" else "ok"
    )
    c = TestClient(app)
    c.lamlog = lamlog  # expose for assertions
    return c


def _login(client: TestClient) -> None:
    r = client.post("/api/auth/dev-login")
    assert r.status_code == 200


# -- envelope + correlation -------------------------------------------------

def test_health_envelope_and_correlation_header(client: TestClient) -> None:
    r = client.get("/api/healthz")
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True and body["error"] is None
    assert body["data"]["app"] == "Data Profiling Utility"
    assert body["correlationId"].startswith("corr-")
    assert r.headers["X-Correlation-ID"] == body["correlationId"]
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_incoming_correlation_id_is_reused(client: TestClient) -> None:
    r = client.get("/api/healthz", headers={"X-Correlation-ID": "corr-caller"})
    assert r.json()["correlationId"] == "corr-caller"


# -- auth -------------------------------------------------------------------

def test_auth_status_unauthenticated(client: TestClient) -> None:
    body = client.get("/api/auth/status").json()
    assert body["data"]["authenticated"] is False
    assert body["data"]["devAuthEnabled"] is True


def test_dev_login_then_me(client: TestClient) -> None:
    _login(client)
    body = client.get("/api/auth/me").json()
    assert body["success"] is True
    assert body["data"]["display_name"] == "Dev User"
    assert body["data"]["auth_method"] == "dev"


def test_me_requires_auth(client: TestClient) -> None:
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"


def test_logout_clears_session(client: TestClient) -> None:
    _login(client)
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401


def test_dev_login_disabled_in_prod() -> None:
    settings = Settings(environment="prod", dev_auth_enabled=False, session_secret="x")
    app = create_app(settings, LamLog(SQLiteStore(":memory:")))
    app.state.connection_factory = lambda req, s: FakeConnection()
    r = TestClient(app).post("/api/auth/dev-login")
    assert r.status_code == 403


def test_login_without_entra_configured(client: TestClient) -> None:
    r = client.get("/api/auth/login")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "MFA_REQUIRED"


# -- connection test --------------------------------------------------------

def test_connection_test_requires_auth(client: TestClient) -> None:
    r = client.post("/api/connections/test", json={"server": "sql-01"})
    assert r.status_code == 401


def test_connection_test_success(client: TestClient) -> None:
    _login(client)
    r = client.post("/api/connections/test", json={"server": "sql-01", "database": "master"})
    data = r.json()["data"]
    assert data["status"] == "succeeded"
    assert data["server"] == "sql-01"
    assert data["authenticated_identity"] == "dev@lam"
    assert data["server_version"].startswith("Microsoft SQL Server")
    assert data["latency_ms"] >= 0


def test_connection_test_failure_is_safe(client: TestClient) -> None:
    _login(client)
    r = client.post("/api/connections/test", json={"server": "bad"})
    data = r.json()["data"]
    assert data["status"] == "failed"
    assert data["error_code"] in {"CONNECTION_FAILED", "CONNECTION_TIMEOUT"}
    assert data["guidance"]
    # the raw secret/connection string must not leak into the response
    blob = json.dumps(data)
    assert "Secret1" not in blob and "sql-prod" not in blob


# -- discovery --------------------------------------------------------------

def test_list_databases(client: TestClient) -> None:
    _login(client)
    body = client.get("/api/databases", params={"server": "sql-01"}).json()
    names = [d["name"] for d in body["data"]["databases"]]
    assert names == ["CustomerAnalytics", "Sales"]
    assert body["data"]["databases"][1]["read_only"] is True


def test_list_objects(client: TestClient) -> None:
    _login(client)
    body = client.get("/api/objects", params={"server": "sql-01", "database": "Sales"}).json()
    objs = body["data"]["objects"]
    assert len(objs) == 1
    assert objs[0]["schema_name"] == "dbo" and objs[0]["name"] == "member"
    assert objs[0]["column_count"] == 2
    assert body["data"]["schemas"][0]["table_count"] == 1


def test_discovery_requires_auth(client: TestClient) -> None:
    assert client.get("/api/databases", params={"server": "s"}).status_code == 401


# -- LamLog UI + traceability ----------------------------------------------

def test_lamlog_requires_auth(client: TestClient) -> None:
    assert client.get("/api/lamlog").status_code == 401


def test_operations_are_logged_with_correlation(client: TestClient) -> None:
    _login(client)
    cid = client.get("/api/databases", params={"server": "sql-01"},
                     headers={"X-Correlation-ID": "corr-trace"}).json()["correlationId"]
    assert cid == "corr-trace"
    events = client.get("/api/lamlog",
                        params={"correlation_id_filter": "corr-trace"}).json()["data"]["events"]
    types = {e["event_type"] for e in events}
    assert "DATABASE_DISCOVERY_STARTED" in types
    assert "DATABASE_DISCOVERY_COMPLETED" in types


def test_no_tokens_or_secrets_in_lamlog(client: TestClient) -> None:
    _login(client)
    client.post("/api/connections/test", json={"server": "bad"})
    events = client.get("/api/lamlog").json()["data"]["events"]
    blob = json.dumps(events)
    assert "Secret1" not in blob and "sql-prod" not in blob


def test_lamlog_summary(client: TestClient) -> None:
    _login(client)
    client.post("/api/connections/test", json={"server": "bad"})  # generates an error event
    summary = client.get("/api/lamlog/summary").json()["data"]
    assert summary["errors"] >= 1
    assert summary["availability"]["available"] is True

"""Local metadata cache: refresh once, then browse offline (no source query per click)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from dpu.app import create_app
from dpu.config import Settings
from dpu.demo.connection import DemoConnection
from dpu.lamlog import LamLog, SQLiteStore


class CountingConnection(DemoConnection):
    """Counts source queries so we can prove browsing is served from cache."""

    queries = 0

    def execute_query(self, query, parameters=None):
        CountingConnection.queries += 1
        return super().execute_query(query, parameters)


@pytest.fixture
def client() -> TestClient:
    CountingConnection.queries = 0
    settings = Settings(environment="test", dev_auth_enabled=True, session_secret="s")
    app = create_app(settings, LamLog(SQLiteStore(":memory:"), environment="test"))
    app.state.connection_factory = lambda req, s: CountingConnection(req.database)
    c = TestClient(app)
    c.post("/api/auth/dev-login")
    return c


def _refresh(client: TestClient) -> dict:
    return client.post("/api/metadata/refresh",
                       params={"server": "demo", "wait": True}).json()["data"]


def test_refresh_populates_cache(client: TestClient) -> None:
    rec = _refresh(client)
    assert rec["status"] == "completed"
    assert rec["objects_written"] >= 2
    assert rec["columns_written"] > 0


def test_browse_databases_from_cache(client: TestClient) -> None:
    _refresh(client)
    data = client.get("/api/metadata/databases").json()["data"]
    assert {d["database_name"] for d in data["databases"]} == {"CustomerAnalytics", "HealthClaims"}
    assert data["last_refreshed_at"]
    assert data["stale"] is False


def test_browsing_does_not_touch_the_source(client: TestClient) -> None:
    """The whole point: after one refresh, clicking around costs zero source queries."""
    _refresh(client)
    CountingConnection.queries = 0
    client.get("/api/metadata/databases")
    client.get("/api/metadata/schemas", params={"database": "CustomerAnalytics"})
    client.get("/api/metadata/tables", params={"database": "CustomerAnalytics"})
    client.get("/api/metadata/columns", params={"database": "CustomerAnalytics",
                                                "schema": "dbo", "table": "customers"})
    assert CountingConnection.queries == 0, "cached browsing must not query the source"


def test_schemas_tables_columns_from_cache(client: TestClient) -> None:
    _refresh(client)
    schemas = client.get("/api/metadata/schemas",
                         params={"database": "HealthClaims"}).json()["data"]["schemas"]
    assert any(s["schema_name"] == "claims" for s in schemas)

    tables = client.get("/api/metadata/tables",
                        params={"database": "HealthClaims"}).json()["data"]["tables"]
    assert any(t["object_name"] == "member_claims" for t in tables)

    cols = client.get("/api/metadata/columns",
                      params={"database": "HealthClaims", "schema": "claims",
                              "table": "member_claims"}).json()["data"]["columns"]
    names = {c["column_name"] for c in cols}
    assert {"patient_id", "mrn", "diagnosis_code"} <= names
    assert all(c["ordinal_position"] is not None for c in cols)


def test_freshness_reported(client: TestClient) -> None:
    _refresh(client)
    f = client.get("/api/metadata/freshness").json()["data"]
    assert f["last_refreshed_at"]
    assert f["age_hours"] is not None and f["age_hours"] < 1
    assert f["recent_refreshes"][0]["status"] == "completed"


def test_stale_when_never_refreshed(client: TestClient) -> None:
    data = client.get("/api/metadata/databases").json()["data"]
    assert data["databases"] == []
    assert data["stale"] is True


def test_columns_404_when_not_cached(client: TestClient) -> None:
    r = client.get("/api/metadata/columns",
                   params={"database": "Nope", "schema": "dbo", "table": "x"})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "METADATA_RETRIEVAL_FAILED"


def test_refresh_is_idempotent(client: TestClient) -> None:
    first = _refresh(client)
    second = _refresh(client)
    assert second["objects_written"] == first["objects_written"]
    tables = client.get("/api/metadata/tables",
                        params={"database": "CustomerAnalytics"}).json()["data"]["tables"]
    assert len([t for t in tables if t["object_name"] == "customers"]) == 1, "no duplicates"


def test_metadata_endpoints_require_auth() -> None:
    settings = Settings(environment="test", dev_auth_enabled=True, session_secret="s")
    app = create_app(settings, LamLog(SQLiteStore(":memory:")))
    assert TestClient(app).get("/api/metadata/databases").status_code == 401

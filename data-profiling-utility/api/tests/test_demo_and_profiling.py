"""Demo data source + end-to-end profiling run (reusing the standalone engine)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from dpu.app import create_app
from dpu.config import Settings
from dpu.demo.connection import DemoConnection
from dpu.lamlog import LamLog, SQLiteStore


@pytest.fixture
def client() -> TestClient:
    settings = Settings(environment="test", dev_auth_enabled=True, session_secret="s")
    app = create_app(settings, LamLog(SQLiteStore(":memory:"), environment="test"))
    c = TestClient(app)
    c.post("/api/auth/dev-login")  # sets session cookie on the client
    return c


# -- DemoConnection unit ----------------------------------------------------

def test_demo_connection_answers_metadata_queries() -> None:
    conn = DemoConnection("CustomerAnalytics")
    assert conn.execute_query("SELECT @@VERSION AS version, SUSER_SNAME() AS identity")[0]["identity"]
    dbs = conn.execute_query("SELECT name FROM sys.databases WHERE database_id > 4")
    assert {d["name"] for d in dbs} == {"CustomerAnalytics", "HealthClaims"}
    cols = conn.execute_query("SELECT ... FROM INFORMATION_SCHEMA.COLUMNS ...")
    assert any(c["column_name"] == "email_address" for c in cols)


def test_demo_connection_sampling_query() -> None:
    conn = DemoConnection("CustomerAnalytics")
    q = "SELECT TOP (5) [ssn] AS val FROM [dbo].[customers] WHERE [ssn] IS NOT NULL"
    rows = conn.execute_query(q)
    assert len(rows) == 5
    assert all("-" in r["val"] for r in rows)  # ssn shape


# -- discovery on demo data via the API -------------------------------------

def test_demo_databases_and_objects(client: TestClient) -> None:
    dbs = client.get("/api/databases", params={"server": "demo"}).json()["data"]["databases"]
    assert {d["name"] for d in dbs} == {"CustomerAnalytics", "HealthClaims"}
    objs = client.get("/api/objects",
                      params={"server": "demo", "database": "CustomerAnalytics"}).json()["data"]
    assert any(o["name"] == "customers" for o in objs["objects"])
    customers = next(o for o in objs["objects"] if o["name"] == "customers")
    assert customers["column_count"] >= 10


def test_demo_connection_test_succeeds(client: TestClient) -> None:
    r = client.post("/api/connections/test", json={"server": "demo"})
    assert r.json()["data"]["status"] == "succeeded"


# -- full profiling run -----------------------------------------------------

def _run_and_wait(client: TestClient, database: str, objects: list[dict]) -> dict:
    created = client.post("/api/runs", json={
        "server": "demo", "database": database, "objects": objects,
        "options": {"sample_rows": 200},
    }).json()["data"]
    run_id = created["run_id"]
    for _ in range(50):
        st = client.get(f"/api/runs/{run_id}/status").json()["data"]
        if st["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)
    assert st["status"] == "completed", st
    return client.get(f"/api/runs/{run_id}/results").json()["data"]


def test_profiling_run_detects_pii(client: TestClient) -> None:
    results = _run_and_wait(client, "CustomerAnalytics",
                            [{"schema_name": "dbo", "table": "customers"}])
    by_col = {c["column_name"]: c for c in results["columns"]}
    assert by_col["email_address"]["sensitive_type"] == "EMAIL_ADDRESS"
    assert by_col["email_address"]["confidence_score"] >= 50
    assert by_col["ssn"]["sensitive_type"] == "SSN"
    assert by_col["ssn"]["privacy_risk_level"] == "CRITICAL"
    # trap columns must NOT be confirmed sensitive
    assert by_col["order_number"]["confidence_score"] < 50
    assert results["summary"]["sensitive_columns"] >= 5


def test_profiling_run_detects_phi(client: TestClient) -> None:
    results = _run_and_wait(client, "HealthClaims",
                            [{"schema_name": "claims", "table": "member_claims"}])
    by_col = {c["column_name"]: c for c in results["columns"]}
    assert by_col["mrn"]["sensitive_type"] == "MEDICAL_RECORD_NUMBER"
    assert by_col["diagnosis_code"]["sensitive_type"] == "DIAGNOSIS"
    assert by_col["npi"]["sensitive_type"] == "NPI"
    # cross-column PHI finding present (patient/member + claim/diagnosis)
    assert results["findings"], "expected a table-level quasi-identifier finding"


def test_results_masked_no_raw_values(client: TestClient) -> None:
    results = _run_and_wait(client, "CustomerAnalytics",
                            [{"schema_name": "dbo", "table": "customers"}])
    import json
    blob = json.dumps(results)
    # a real generated SSN value must not appear; evidence is masked
    conn = DemoConnection("CustomerAnalytics")
    a_real_ssn = conn.execute_query(
        "SELECT TOP (1) [ssn] AS val FROM [dbo].[customers] WHERE [ssn] IS NOT NULL")[0]["val"]
    assert a_real_ssn not in blob


def test_sensitive_endpoint(client: TestClient) -> None:
    created = client.post("/api/runs", json={
        "server": "demo", "database": "CustomerAnalytics",
        "objects": [{"schema_name": "dbo", "table": "customers"}],
    }).json()["data"]
    run_id = created["run_id"]
    for _ in range(50):
        if client.get(f"/api/runs/{run_id}/status").json()["data"]["status"] == "completed":
            break
        time.sleep(0.1)
    sens = client.get(f"/api/runs/{run_id}/sensitive").json()["data"]
    assert sens["count"] >= 5
    assert all(f["sensitive_type"] != "NONE" for f in sens["findings"])


def test_run_history_and_traceability(client: TestClient) -> None:
    _run_and_wait(client, "CustomerAnalytics", [{"schema_name": "dbo", "table": "customers"}])
    runs = client.get("/api/runs").json()["data"]["runs"]
    assert len(runs) >= 1
    run_id = runs[0]["run_id"]
    # the run is traceable in LamLog by run_id
    events = client.get("/api/lamlog", params={"run_id": run_id}).json()["data"]["events"]
    types = {e["event_type"] for e in events}
    assert "PROFILING_RUN_CREATED" in types
    assert "PROFILING_RUN_COMPLETED" in types


def test_run_requires_auth() -> None:
    settings = Settings(environment="test", dev_auth_enabled=True, session_secret="s")
    app = create_app(settings, LamLog(SQLiteStore(":memory:")))
    r = TestClient(app).post("/api/runs", json={
        "server": "demo", "database": "CustomerAnalytics",
        "objects": [{"schema_name": "dbo", "table": "customers"}]})
    assert r.status_code == 401

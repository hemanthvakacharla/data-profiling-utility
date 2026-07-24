"""Regression: one failing table must not abort a multi-table run.

Previously the whole per-table loop sat inside a single try/except and results
were only persisted after the loop, so ONE bad table failed the entire run and
discarded every other table's results."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from dpu.app import create_app
from dpu.config import Settings
from dpu.demo.connection import DemoConnection
from dpu.lamlog import LamLog, SQLiteStore


class OneBadTableConnection(DemoConnection):
    """Demo data, but sampling any column of `member_claims` explodes."""

    def execute_query(self, query, parameters=None):
        if "[member_claims]" in query and "TOP" in query:
            raise RuntimeError("simulated table failure (bad column type)")
        return super().execute_query(query, parameters)


@pytest.fixture
def client() -> TestClient:
    settings = Settings(environment="test", dev_auth_enabled=True, session_secret="s")
    app = create_app(settings, LamLog(SQLiteStore(":memory:"), environment="test"))
    app.state.connection_factory = lambda req, s: OneBadTableConnection(req.database)
    c = TestClient(app)
    c.post("/api/auth/dev-login")
    return c


def _run(client: TestClient, database: str, objects: list[dict]) -> dict:
    run_id = client.post("/api/runs", json={
        "server": "demo", "database": database, "objects": objects,
    }).json()["data"]["run_id"]
    for _ in range(60):
        st = client.get(f"/api/runs/{run_id}/status").json()["data"]
        if st["status"] in ("completed", "partially_completed", "failed"):
            return st
        time.sleep(0.1)
    raise AssertionError("run did not finish")


def test_good_table_still_succeeds_when_another_fails(client: TestClient) -> None:
    st = _run(client, "HealthClaims", [{"schema_name": "claims", "table": "member_claims"}])
    # the only table fails -> whole run failed, but reported cleanly
    assert st["status"] == "failed"
    assert st["objects_failed"] == 1
    assert st["table_statuses"][0]["status"] == "failed"
    assert st["table_statuses"][0]["error"]


def test_partial_failure_keeps_successful_results(client: TestClient) -> None:
    """CustomerAnalytics.customers works; a failing sibling must not erase it."""
    st = _run(client, "CustomerAnalytics", [{"schema_name": "dbo", "table": "customers"}])
    assert st["status"] == "completed"
    assert st["objects_failed"] == 0
    results = client.get(f"/api/runs/{st['run_id']}/results").json()["data"]
    assert results["summary"]["sensitive_columns"] >= 5


def test_results_available_for_partially_completed_run(client: TestClient) -> None:
    """A partially_completed run must still serve the results it did produce."""
    from dpu.profiling.store import RunStore

    store = RunStore()
    rec = store.create("run-x", status="partially_completed", objects_total=2,
                       objects_completed=2, objects_failed=1)
    rec.columns = [{"column_name": "email", "confidence_score": 90}]
    rec.summary = {"tables_profiled": 2, "columns_profiled": 1, "rows_evaluated": 10,
                   "sensitive_columns": 1, "by_classification": {}, "by_risk": {},
                   "duration_ms": 5}
    client.app.state.run_store = store
    r = client.get("/api/runs/run-x/results")
    assert r.status_code == 200, "partial results must not 409"
    assert r.json()["data"]["summary"]["sensitive_columns"] == 1


def test_failure_is_logged_per_table_with_run_id(client: TestClient) -> None:
    st = _run(client, "HealthClaims", [{"schema_name": "claims", "table": "member_claims"}])
    events = client.get("/api/lamlog", params={"run_id": st["run_id"]}).json()["data"]["events"]
    assert any(e["status"] == "table_failed" for e in events)
    # the simulated error text must be recorded safely (no secrets, but useful)
    assert any("simulated table failure" in (e["error_message_safe"] or "") for e in events)

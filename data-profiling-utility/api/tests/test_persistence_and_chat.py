"""Phase 4/7 (durable results) + Phase 8 (guided chat).

Chat must answer ONLY from the local metadata cache and persisted results —
never by querying source data, never by generating SQL."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from dpu.app import create_app
from dpu.chat.intents import Intent, classify, parse_fqn
from dpu.config import Settings
from dpu.demo.connection import DemoConnection
from dpu.lamlog import LamLog, SQLiteStore


@pytest.fixture
def client() -> TestClient:
    settings = Settings(environment="test", dev_auth_enabled=True, session_secret="s")
    app = create_app(settings, LamLog(SQLiteStore(":memory:"), environment="test"))
    app.state.connection_factory = lambda req, s: DemoConnection(req.database)
    c = TestClient(app)
    c.post("/api/auth/dev-login")
    c.post("/api/metadata/refresh", params={"server": "demo", "wait": True})
    return c


def _profile(client: TestClient, database="CustomerAnalytics", schema="dbo", table="customers"):
    run_id = client.post("/api/runs", json={
        "server": "demo", "database": database,
        "objects": [{"schema_name": schema, "table": table}],
    }).json()["data"]["run_id"]
    for _ in range(60):
        st = client.get(f"/api/runs/{run_id}/status").json()["data"]
        if st["status"] in ("completed", "partially_completed", "failed"):
            return run_id
        time.sleep(0.1)
    raise AssertionError("run did not finish")


# ---------- Phase 4/7: durable persistence ----------

def test_run_and_results_persisted(client: TestClient) -> None:
    run_id = _profile(client)
    rs = client.app.state.results_store
    req = rs.get_request(run_id)
    assert req["status"] == "completed"
    assert req["objects_total"] == 1
    assert rs.table_results(run_id), "table result must be persisted"
    assert rs.column_results(run_id), "column results must be persisted"


def test_request_objects_tracked(client: TestClient) -> None:
    run_id = _profile(client)
    objs = client.app.state.results_store.request_objects(run_id)
    assert len(objs) == 1
    assert objs[0]["status"] == "completed"
    assert objs[0]["object_name"] == "customers"


def test_sensitive_findings_persisted_and_masked(client: TestClient) -> None:
    run_id = _profile(client)
    rs = client.app.state.results_store
    findings = rs.findings_for_table("CustomerAnalytics", "dbo", "customers")
    assert len(findings) >= 5
    # evidence must be the masked engine summary, never a raw value
    real_ssn = DemoConnection("CustomerAnalytics").execute_query(
        "SELECT TOP (1) [ssn] AS val FROM [dbo].[customers] WHERE [ssn] IS NOT NULL")[0]["val"]
    for f in findings:
        assert real_ssn not in (f["masked_evidence"] or "")
        assert f["review_status"] == "pending"


def test_results_survive_a_new_app_instance(tmp_path) -> None:
    """Durability: a restart must not lose profiling results."""
    db = str(tmp_path / "results.sqlite")
    settings = Settings(environment="test", dev_auth_enabled=True, session_secret="s",
                        results_db_path=db)
    app = create_app(settings, LamLog(SQLiteStore(":memory:")))
    app.state.connection_factory = lambda req, s: DemoConnection(req.database)
    c = TestClient(app)
    c.post("/api/auth/dev-login")
    run_id = _profile(c)

    # brand-new app pointed at the same file
    app2 = create_app(Settings(environment="test", dev_auth_enabled=True,
                               session_secret="s", results_db_path=db),
                      LamLog(SQLiteStore(":memory:")))
    assert app2.state.results_store.get_request(run_id) is not None
    assert app2.state.results_store.column_results(run_id)


# ---------- Phase 8: intent classification ----------

@pytest.mark.parametrize(("text", "expected"), [
    ("Which columns appear to contain PHI or PII?", Intent.SENSITIVE_FINDINGS),
    ("Which columns contain nulls?", Intent.NULL_ANALYSIS),
    ("Which columns are unique?", Intent.UNIQUENESS),
    ("Show me the profiling summary.", Intent.PROFILE_SUMMARY),
    ("List tables in this schema.", Intent.LIST_TABLES),
    ("List schemas.", Intent.LIST_SCHEMAS),
    ("Show databases", Intent.LIST_DATABASES),
    ("Show the column list and data types.", Intent.SHOW_COLUMNS),
    ("When was this table last profiled?", Intent.LAST_PROFILED),
    ("Show profiling errors.", Intent.SHOW_ERRORS),
    ("Start a new profiling run for this table.", Intent.START_PROFILE),
    ("Show recent profiling runs", Intent.RUN_HISTORY),
    ("help", Intent.HELP),
    ("asdfqwerty", Intent.UNKNOWN),
])
def test_intent_classification(text: str, expected: Intent) -> None:
    assert classify(text) is expected


def test_fqn_parsing() -> None:
    assert parse_fqn("CustomerAnalytics.dbo.customers") == ("CustomerAnalytics", "dbo", "customers")
    assert parse_fqn("not a table") is None


# ---------- Phase 8: guided chat behaviour ----------

def _session(client: TestClient) -> str:
    d = client.post("/api/chat/session").json()["data"]
    assert d["welcome"].startswith("What profiling information")
    assert d["suggestions"]
    return d["session_id"]


def _ask(client: TestClient, sid: str, text: str) -> dict:
    return client.post("/api/chat/message",
                       json={"session_id": sid, "message": text}).json()["data"]


def test_guided_flow_lists_from_cache(client: TestClient) -> None:
    sid = _session(client)
    r = _ask(client, sid, "List databases")
    assert "CustomerAnalytics" in r["data"]["databases"]
    assert r["source"] == "metadata cache"


def test_chat_asks_for_context_when_missing(client: TestClient) -> None:
    sid = _session(client)
    r = _ask(client, sid, "Which columns contain nulls?")
    assert r["data"]["choice_type"] == "database"
    assert "Which database" in r["answer"]


def test_fqn_sets_context_and_validates(client: TestClient) -> None:
    sid = _session(client)
    r = _ask(client, sid, "CustomerAnalytics.dbo.customers")
    assert r["context"]["table"] == "customers"
    r2 = _ask(client, sid, "NoSuch.db.table")
    assert "can't find" in r2["answer"]


def test_unprofiled_table_offers_to_profile(client: TestClient) -> None:
    sid = _session(client)
    _ask(client, sid, "HealthClaims.claims.member_claims")
    r = _ask(client, sid, "Show me the profiling summary.")
    assert "not been profiled" in r["answer"]
    assert any(a["action"] == "start_profile" for a in r["actions"])


def test_summary_from_persisted_results(client: TestClient) -> None:
    _profile(client)
    sid = _session(client)
    _ask(client, sid, "CustomerAnalytics.dbo.customers")
    r = _ask(client, sid, "Show me the profiling summary.")
    assert "latest profile" in r["answer"]
    assert r["source"].startswith("run ")
    assert r["data"]["sensitive"] >= 5


def test_sensitive_answer_is_masked(client: TestClient) -> None:
    _profile(client)
    sid = _session(client)
    _ask(client, sid, "CustomerAnalytics.dbo.customers")
    r = _ask(client, sid, "Which columns appear to contain PHI or PII?")
    assert r["data"]["findings"]
    assert "probabilistic" in r["answer"]
    real_ssn = DemoConnection("CustomerAnalytics").execute_query(
        "SELECT TOP (1) [ssn] AS val FROM [dbo].[customers] WHERE [ssn] IS NOT NULL")[0]["val"]
    assert real_ssn not in str(r)


def test_columns_answer_from_metadata_cache(client: TestClient) -> None:
    sid = _session(client)
    _ask(client, sid, "CustomerAnalytics.dbo.customers")
    r = _ask(client, sid, "Show the column list and data types.")
    assert r["source"] == "metadata cache"
    assert any(c["column"] == "email_address" for c in r["data"]["columns"])


def test_context_endpoints(client: TestClient) -> None:
    sid = _session(client)
    client.post("/api/chat/context", params={"session_id": sid},
                json={"database": "CustomerAnalytics", "schema_name": "dbo"})
    ctx = client.get("/api/chat/context", params={"session_id": sid}).json()["data"]
    assert ctx["database"] == "CustomerAnalytics" and ctx["schema"] == "dbo"
    sug = client.get("/api/chat/suggestions", params={"session_id": sid}).json()["data"]
    assert "List tables in this schema." in sug["suggestions"]


def test_unknown_question_returns_guidance_not_a_guess(client: TestClient) -> None:
    sid = _session(client)
    r = _ask(client, sid, "zzz nonsense qqq")
    assert r["intent"] == "UNKNOWN"
    assert r["suggestions"], "must offer guided options instead of guessing"
    assert r["data"] == {}


def test_chat_requires_auth() -> None:
    settings = Settings(environment="test", dev_auth_enabled=True, session_secret="s")
    app = create_app(settings, LamLog(SQLiteStore(":memory:")))
    assert TestClient(app).post("/api/chat/session").status_code == 401

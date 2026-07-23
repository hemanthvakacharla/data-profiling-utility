"""LamLog: structured events, correlation/run propagation, redaction, safe failure."""

from __future__ import annotations

import pytest

from dpu.lamlog import EventType, LamLog, LogLevel, SQLiteStore
from dpu.lamlog.contract import LamLogEvent
from dpu.lamlog.redaction import safe_error, sanitize_mapping, scrub_text


@pytest.fixture
def lamlog() -> LamLog:
    return LamLog(SQLiteStore(":memory:"), environment="test")


# -- basic emit -------------------------------------------------------------

def test_emit_persists_structured_event(lamlog: LamLog) -> None:
    lamlog.info(EventType.APP_STARTED, "startup")
    rows = lamlog.query()
    assert len(rows) == 1
    assert rows[0]["event_type"] == EventType.APP_STARTED
    assert rows[0]["operation"] == "startup"
    assert rows[0]["level"] == "INFORMATION"
    assert rows[0]["environment"] == "test"
    assert rows[0]["timestamp_utc"].endswith("+00:00")


def test_levels(lamlog: LamLog) -> None:
    lamlog.info(EventType.HEALTH_CHECK, "h")
    lamlog.warning(EventType.CONNECTION_TIMED_OUT, "c")
    lamlog.emit(EventType.APP_ERROR, "e", LogLevel.CRITICAL)
    levels = {r["level"] for r in lamlog.query()}
    assert levels == {"INFORMATION", "WARNING", "CRITICAL"}


# -- correlation / run propagation (Section 10.6) --------------------------

def test_bind_propagates_correlation_and_run_ids(lamlog: LamLog) -> None:
    with lamlog.bind(correlation_id="corr-1", run_id="run-1", user_id="u@x"):
        lamlog.info(EventType.PROFILING_RUN_STARTED, "start")
        lamlog.info(EventType.PROFILING_RUN_COMPLETED, "done")
    rows = lamlog.query()
    assert all(r["correlation_id"] == "corr-1" for r in rows)
    assert all(r["run_id"] == "run-1" for r in rows)
    assert all(r["user_id"] == "u@x" for r in rows)


def test_bind_scopes_context(lamlog: LamLog) -> None:
    with lamlog.bind(correlation_id="corr-A"):
        lamlog.info(EventType.SERVER_SELECTED, "a")
    lamlog.info(EventType.SERVER_SELECTED, "b")  # outside the bind
    rows = {r["operation"]: r for r in lamlog.query()}
    assert rows["a"]["correlation_id"] == "corr-A"
    assert rows["b"]["correlation_id"] is None


def test_explicit_fields_override_context(lamlog: LamLog) -> None:
    with lamlog.bind(correlation_id="corr-ctx"):
        lamlog.info(EventType.DATABASE_SELECTED, "sel", database="Sales", server="srv1")
    row = lamlog.query()[0]
    assert row["database"] == "Sales"
    assert row["server"] == "srv1"
    assert row["correlation_id"] == "corr-ctx"


# -- redaction (Sections 10.5) ---------------------------------------------

def test_forbidden_keys_are_dropped(lamlog: LamLog) -> None:
    lamlog.info(EventType.AUTH_SUCCEEDED, "login",
                access_token="eyJabc.def.ghi", password="hunter2", note="ok")
    row = lamlog.query()[0]
    extra = row["extra"]
    assert extra.get("access_token") == "[REDACTED]"
    assert extra.get("password") == "[REDACTED]"
    assert extra.get("note") == "ok"


def test_token_scrubbed_from_free_text() -> None:
    scrubbed = scrub_text("token eyJhbGciOiJI.eyJzdWIiOiJ4.sig and pwd=Secret123")
    assert "eyJhbGciOiJI" not in scrubbed
    assert "Secret123" not in scrubbed


@pytest.mark.parametrize(
    "text",
    ["ssn 123-45-6789", "mail a@b.com", "card 4111 1111 1111 1111", "call 415-555-0132"],
)
def test_sensitive_shapes_scrubbed(text: str) -> None:
    out = scrub_text(text)
    assert "123-45-6789" not in out
    assert "a@b.com" not in out
    assert "4111 1111 1111 1111" not in out
    assert "415-555-0132" not in out


def test_error_message_sanitized(lamlog: LamLog) -> None:
    exc = ValueError("failed for user a@b.com with pwd=Secret1 on Server=sql-prod;")
    lamlog.error(EventType.CONNECTION_TEST_FAILED, "test", error=exc, error_code="CONNECTION_FAILED")
    row = lamlog.query()[0]
    assert "a@b.com" not in row["error_message_safe"]
    assert "Secret1" not in row["error_message_safe"]
    assert "sql-prod" not in row["error_message_safe"]
    assert row["error_category"] == "ValueError"
    assert row["level"] == "ERROR"


def test_sanitize_mapping_nested() -> None:
    out = sanitize_mapping({"outer": {"password": "x", "email": "a@b.com"}, "ok": 1})
    assert out["outer"]["password"] == "[REDACTED]"
    assert "a@b.com" not in str(out)
    assert out["ok"] == 1


def test_safe_error_returns_category_and_message() -> None:
    cat, msg = safe_error(RuntimeError("boom a@b.com"))
    assert cat == "RuntimeError"
    assert "a@b.com" not in msg


# -- query + filter (Section 10.8) -----------------------------------------

def test_query_filters(lamlog: LamLog) -> None:
    lamlog.info(EventType.CONNECTION_TEST_SUCCEEDED, "ok", server="srv1", database="A")
    lamlog.error(EventType.CONNECTION_TEST_FAILED, "bad", server="srv2")
    assert len(lamlog.query(filters={"server": "srv1"})) == 1
    assert len(lamlog.query(filters={"level": "ERROR"})) == 1
    assert len(lamlog.query(filters={"database": "A"})) == 1


def test_query_text_search(lamlog: LamLog) -> None:
    lamlog.info(EventType.SCHEMA_DISCOVERY_COMPLETED, "discover-schemas")
    lamlog.info(EventType.DATABASE_SELECTED, "select-database")
    assert len(lamlog.query(text="schema")) == 1


def test_query_newest_first_and_limit(lamlog: LamLog) -> None:
    for i in range(5):
        lamlog.info(EventType.HEALTH_CHECK, f"h{i}")
    rows = lamlog.query(limit=2)
    assert len(rows) == 2
    assert rows[0]["operation"] == "h4"


# -- dashboard summary (Section 10.9) --------------------------------------

def test_summary_counts(lamlog: LamLog) -> None:
    lamlog.error(EventType.PROFILING_RUN_FAILED, "f1")
    lamlog.emit(EventType.APP_ERROR, "f2", LogLevel.CRITICAL)
    lamlog.warning(EventType.CONNECTION_TIMED_OUT, "w1")
    summary = lamlog.summary()
    assert summary["errors"] == 2  # ERROR + CRITICAL
    assert summary["warnings"] == 1
    assert summary["availability"]["available"] is True


# -- safe failure (Section 10.7) -------------------------------------------

class BrokenStore(SQLiteStore):
    def write(self, event: LamLogEvent) -> int:
        raise RuntimeError("store down")


def test_lamlog_failure_does_not_raise_and_marks_unavailable() -> None:
    log = LamLog(BrokenStore(":memory:"))
    log.info(EventType.APP_STARTED, "startup")  # must not raise
    assert log.available is False
    assert log.status()["message"] == "LamLog is currently unavailable"
    assert log.status()["buffered_events"] == 1


def test_buffer_flushes_on_recovery() -> None:
    log = LamLog(SQLiteStore(":memory:"))
    log._buffer.append(  # simulate a previously buffered event
        LamLogEvent(timestamp_utc="2026-01-01T00:00:00+00:00", level="ERROR",
                    event_type=EventType.APP_ERROR, operation="buffered")
    )
    log.info(EventType.APP_STARTED, "recovered")
    ops = {r["operation"] for r in log.query()}
    assert {"buffered", "recovered"} <= ops

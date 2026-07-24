"""Durable profiling request/result persistence (SQLite).

Results survive restarts and are the data source the chat answers from, so users
don't rescan the source to ask a question. Written INCREMENTALLY (per table), so
a partially-completed run still has real, queryable results.

Table names follow the profiling_* convention from the specification.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS profiling_request (
    request_id TEXT PRIMARY KEY, run_id TEXT, request_type TEXT, execution_mode TEXT,
    connection_id TEXT, server TEXT, database_name TEXT, schema_name TEXT,
    profiling_mode TEXT, sample_percentage REAL, max_rows INTEGER,
    full_scan_flag INTEGER, phi_pii_enabled INTEGER, status TEXT,
    requested_by TEXT, requested_at TEXT, completed_at TEXT,
    correlation_id TEXT, fabric_job_id TEXT,
    objects_total INTEGER DEFAULT 0, objects_completed INTEGER DEFAULT 0,
    objects_failed INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS profiling_request_object (
    request_object_id TEXT PRIMARY KEY, request_id TEXT, run_id TEXT,
    database_name TEXT, schema_name TEXT, object_name TEXT, object_type TEXT,
    execution_order INTEGER, status TEXT, retry_count INTEGER DEFAULT 0,
    started_at TEXT, completed_at TEXT, error_code TEXT, safe_error_message TEXT
);
CREATE TABLE IF NOT EXISTS profiling_table_result (
    result_id TEXT PRIMARY KEY, run_id TEXT, request_object_id TEXT,
    database_name TEXT, schema_name TEXT, table_name TEXT,
    row_count INTEGER, column_count INTEGER, sensitive_column_count INTEGER,
    warning_count INTEGER, error_count INTEGER, quality_score REAL,
    started_at TEXT, completed_at TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS profiling_column_result (
    column_result_id TEXT PRIMARY KEY, run_id TEXT, database_name TEXT,
    schema_name TEXT, table_name TEXT, column_name TEXT, data_type TEXT,
    row_count INTEGER, null_count INTEGER, null_percentage REAL,
    distinct_count INTEGER, uniqueness_percentage REAL,
    minimum_length INTEGER, maximum_length INTEGER, average_length REAL,
    pattern_summary TEXT, classification TEXT, sensitive_type TEXT,
    confidence_score INTEGER, privacy_risk_level TEXT, recommended_action TEXT,
    evidence_summary TEXT, profile_status TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS profiling_sensitive_finding (
    finding_id TEXT PRIMARY KEY, run_id TEXT, database_name TEXT, schema_name TEXT,
    table_name TEXT, column_name TEXT, classification TEXT, detection_method TEXT,
    confidence_score INTEGER, severity TEXT, finding_count INTEGER,
    masked_evidence TEXT, review_status TEXT DEFAULT 'pending',
    reviewer TEXT, reviewer_notes TEXT, reviewed_at TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS profiling_error (
    error_id TEXT PRIMARY KEY, run_id TEXT, request_object_id TEXT,
    database_name TEXT, schema_name TEXT, table_name TEXT, column_name TEXT,
    profiling_phase TEXT, error_code TEXT, safe_error_message TEXT,
    retryable_flag INTEGER, correlation_id TEXT, occurred_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_res_run ON profiling_table_result(run_id);
CREATE INDEX IF NOT EXISTS ix_col_run ON profiling_column_result(run_id);
CREATE INDEX IF NOT EXISTS ix_col_tbl
    ON profiling_column_result(database_name, schema_name, table_name);
CREATE INDEX IF NOT EXISTS ix_find_tbl
    ON profiling_sensitive_finding(database_name, schema_name, table_name);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _key(*parts: str) -> str:
    return "|".join(str(p) for p in parts)


class ResultsStore:
    def __init__(self, path: str = ":memory:"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    def _exec(self, sql: str, params: tuple = ()) -> None:
        with self._lock:
            self._conn.execute(sql, params)
            self._conn.commit()

    def _rows(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    # -- request lifecycle ----------------------------------------------
    def create_request(self, run_id: str, **f: Any) -> None:
        self._exec(
            "INSERT OR REPLACE INTO profiling_request "
            "(request_id, run_id, request_type, execution_mode, server, database_name, "
            " profiling_mode, max_rows, phi_pii_enabled, status, requested_by, requested_at, "
            " correlation_id, objects_total) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, run_id, f.get("request_type", "profile"),
             f.get("execution_mode", "application"), f.get("server"), f.get("database_name"),
             f.get("profiling_mode", "standard"), f.get("max_rows"),
             int(bool(f.get("phi_pii_enabled", True))), "queued", f.get("requested_by"),
             _now(), f.get("correlation_id"), f.get("objects_total", 0)),
        )

    def add_request_objects(self, run_id: str, objects: list[dict[str, Any]]) -> None:
        for i, o in enumerate(objects):
            rid = _key(run_id, o["schema_name"], o["table"])
            self._exec(
                "INSERT OR REPLACE INTO profiling_request_object "
                "(request_object_id, request_id, run_id, database_name, schema_name, "
                " object_name, execution_order, status) VALUES (?,?,?,?,?,?,?,?)",
                (rid, run_id, run_id, o.get("database_name"), o["schema_name"],
                 o["table"], i, "pending"),
            )

    def set_object_status(self, run_id: str, schema: str, table: str, status: str,
                          error_code: str | None = None, error: str | None = None) -> None:
        self._exec(
            "UPDATE profiling_request_object SET status=?, completed_at=?, error_code=?, "
            "safe_error_message=? WHERE request_object_id=?",
            (status, _now(), error_code, error, _key(run_id, schema, table)),
        )

    def update_request(self, run_id: str, **f: Any) -> None:
        sets, params = [], []
        for col in ("status", "completed_at", "fabric_job_id", "objects_completed",
                    "objects_failed", "execution_mode"):
            if col in f:
                sets.append(f"{col}=?")
                params.append(f[col])
        if not sets:
            return
        params.append(run_id)
        self._exec(f"UPDATE profiling_request SET {', '.join(sets)} WHERE run_id=?",
                   tuple(params))

    # -- results (idempotent: re-running a table replaces its rows) ------
    def save_table_result(self, run_id: str, database: str, schema: str, table: str,
                          columns: list[dict[str, Any]], status: str = "completed") -> None:
        sensitive = [c for c in columns
                     if (c.get("confidence_score") or 0) >= 50
                     and c.get("sensitive_type") not in (None, "NONE")]
        rows = max((c.get("sample_count") or 0) for c in columns) if columns else 0
        self._exec(
            "INSERT OR REPLACE INTO profiling_table_result "
            "(result_id, run_id, request_object_id, database_name, schema_name, table_name, "
            " row_count, column_count, sensitive_column_count, completed_at, status) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (_key(run_id, schema, table), run_id, _key(run_id, schema, table), database,
             schema, table, rows, len(columns), len(sensitive), _now(), status),
        )
        for c in columns:
            self._save_column(run_id, database, schema, table, c)
        for c in sensitive:
            self._save_finding(run_id, database, schema, table, c)

    def _save_column(self, run_id: str, database: str, schema: str, table: str,
                     c: dict[str, Any]) -> None:
        self._exec(
            "INSERT OR REPLACE INTO profiling_column_result "
            "(column_result_id, run_id, database_name, schema_name, table_name, column_name, "
            " data_type, row_count, null_percentage, uniqueness_percentage, classification, "
            " sensitive_type, confidence_score, privacy_risk_level, recommended_action, "
            " evidence_summary, profile_status, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (_key(run_id, schema, table, c.get("column_name")), run_id, database, schema, table,
             c.get("column_name"), c.get("source_data_type"), c.get("sample_count"),
             c.get("null_percentage"), c.get("uniqueness_ratio"), c.get("classification"),
             c.get("sensitive_type"), c.get("confidence_score"), c.get("privacy_risk_level"),
             c.get("recommended_action"), c.get("evidence_summary"), "completed", _now()),
        )

    def _save_finding(self, run_id: str, database: str, schema: str, table: str,
                      c: dict[str, Any]) -> None:
        # evidence_summary is already masked by the engine — no raw values here.
        self._exec(
            "INSERT OR REPLACE INTO profiling_sensitive_finding "
            "(finding_id, run_id, database_name, schema_name, table_name, column_name, "
            " classification, detection_method, confidence_score, severity, masked_evidence, "
            " review_status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (_key(run_id, schema, table, c.get("column_name")), run_id, database, schema, table,
             c.get("column_name"), c.get("sensitive_type"),
             ",".join(c.get("detection_methods") or []), c.get("confidence_score"),
             c.get("privacy_risk_level"), c.get("evidence_summary"), "pending", _now()),
        )

    def save_error(self, run_id: str, database: str, schema: str, table: str,
                   phase: str, error_code: str, message: str,
                   correlation_id: str | None = None, retryable: bool = True) -> None:
        self._exec(
            "INSERT OR REPLACE INTO profiling_error "
            "(error_id, run_id, request_object_id, database_name, schema_name, table_name, "
            " profiling_phase, error_code, safe_error_message, retryable_flag, correlation_id, "
            " occurred_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (_key(run_id, schema, table, phase), run_id, _key(run_id, schema, table), database,
             schema, table, phase, error_code, message, int(retryable), correlation_id, _now()),
        )

    # -- reads (chat + history answer from these) ------------------------
    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._rows("SELECT * FROM profiling_request ORDER BY requested_at DESC LIMIT ?",
                          (limit,))

    def get_request(self, run_id: str) -> dict[str, Any] | None:
        rows = self._rows("SELECT * FROM profiling_request WHERE run_id=?", (run_id,))
        return rows[0] if rows else None

    def table_results(self, run_id: str) -> list[dict[str, Any]]:
        return self._rows("SELECT * FROM profiling_table_result WHERE run_id=?", (run_id,))

    def column_results(self, run_id: str) -> list[dict[str, Any]]:
        return self._rows("SELECT * FROM profiling_column_result WHERE run_id=?", (run_id,))

    def request_objects(self, run_id: str) -> list[dict[str, Any]]:
        return self._rows("SELECT * FROM profiling_request_object WHERE run_id=? "
                          "ORDER BY execution_order", (run_id,))

    def errors(self, run_id: str) -> list[dict[str, Any]]:
        return self._rows("SELECT * FROM profiling_error WHERE run_id=?", (run_id,))

    def latest_run_for_table(self, database: str, schema: str, table: str) -> dict | None:
        rows = self._rows(
            "SELECT * FROM profiling_table_result WHERE database_name=? AND schema_name=? "
            "AND table_name=? ORDER BY completed_at DESC LIMIT 1", (database, schema, table))
        return rows[0] if rows else None

    def columns_for_table(self, database: str, schema: str, table: str,
                          run_id: str | None = None) -> list[dict[str, Any]]:
        if run_id:
            return self._rows(
                "SELECT * FROM profiling_column_result WHERE database_name=? AND schema_name=? "
                "AND table_name=? AND run_id=?", (database, schema, table, run_id))
        latest = self.latest_run_for_table(database, schema, table)
        if not latest:
            return []
        return self.columns_for_table(database, schema, table, latest["run_id"])

    def findings_for_table(self, database: str, schema: str, table: str) -> list[dict[str, Any]]:
        latest = self.latest_run_for_table(database, schema, table)
        if not latest:
            return []
        return self._rows(
            "SELECT * FROM profiling_sensitive_finding WHERE run_id=? AND database_name=? "
            "AND schema_name=? AND table_name=? ORDER BY confidence_score DESC",
            (latest["run_id"], database, schema, table))

    def findings_for_scope(self, database: str, schema: str | None = None) -> list[dict[str, Any]]:
        if schema:
            return self._rows(
                "SELECT * FROM profiling_sensitive_finding WHERE database_name=? AND schema_name=?"
                " ORDER BY confidence_score DESC", (database, schema))
        return self._rows(
            "SELECT * FROM profiling_sensitive_finding WHERE database_name=? "
            "ORDER BY confidence_score DESC", (database,))

    def close(self) -> None:
        with self._lock:
            self._conn.close()

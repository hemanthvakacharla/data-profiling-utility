"""Local metadata cache (SQLite).

Lets the UI/chat browse databases, schemas, tables and columns WITHOUT querying
the live source on every click. Only metadata is stored — never table contents.

Backed by SQLite so it works on any machine with no Fabric dependency; the
methods below are the seam where a Delta/warehouse backend can be swapped in.
Table names follow the profiling_* convention from the specification.
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS profiling_database_metadata (
    connection_id TEXT, database_name TEXT, database_type TEXT, status TEXT,
    active_flag INTEGER DEFAULT 1, last_refreshed_at TEXT,
    PRIMARY KEY (connection_id, database_name)
);
CREATE TABLE IF NOT EXISTS profiling_schema_metadata (
    connection_id TEXT, database_name TEXT, schema_name TEXT,
    active_flag INTEGER DEFAULT 1, last_refreshed_at TEXT,
    PRIMARY KEY (connection_id, database_name, schema_name)
);
CREATE TABLE IF NOT EXISTS profiling_object_metadata (
    connection_id TEXT, database_name TEXT, schema_name TEXT, object_name TEXT,
    object_type TEXT, estimated_row_count INTEGER, column_count INTEGER,
    eligible_for_profiling INTEGER DEFAULT 1, exclusion_reason TEXT,
    active_flag INTEGER DEFAULT 1, last_refreshed_at TEXT,
    PRIMARY KEY (connection_id, database_name, schema_name, object_name)
);
CREATE TABLE IF NOT EXISTS profiling_column_metadata (
    connection_id TEXT, database_name TEXT, schema_name TEXT, object_name TEXT,
    column_name TEXT, ordinal_position INTEGER, data_type TEXT,
    character_length INTEGER, numeric_precision INTEGER, numeric_scale INTEGER,
    nullable_flag INTEGER, primary_key_flag INTEGER DEFAULT 0,
    active_flag INTEGER DEFAULT 1, last_refreshed_at TEXT,
    PRIMARY KEY (connection_id, database_name, schema_name, object_name, column_name)
);
CREATE TABLE IF NOT EXISTS profiling_metadata_refresh_run (
    refresh_id TEXT PRIMARY KEY, connection_id TEXT, scope_type TEXT,
    database_name TEXT, schema_name TEXT, table_name TEXT, status TEXT,
    started_at TEXT, completed_at TEXT, requested_by TEXT, correlation_id TEXT,
    objects_written INTEGER DEFAULT 0, columns_written INTEGER DEFAULT 0,
    error_code TEXT, safe_error_message TEXT
);
CREATE INDEX IF NOT EXISTS ix_obj_scope
    ON profiling_object_metadata(connection_id, database_name, schema_name);
CREATE INDEX IF NOT EXISTS ix_col_scope
    ON profiling_column_metadata(connection_id, database_name, schema_name, object_name);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MetadataStore:
    def __init__(self, path: str = ":memory:"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    # -- refresh runs ----------------------------------------------------
    def start_refresh(self, connection_id: str, scope_type: str, **f: Any) -> str:
        refresh_id = "mdr-" + uuid.uuid4().hex
        with self._lock:
            self._conn.execute(
                "INSERT INTO profiling_metadata_refresh_run "
                "(refresh_id, connection_id, scope_type, database_name, schema_name, "
                " table_name, status, started_at, requested_by, correlation_id) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (refresh_id, connection_id, scope_type, f.get("database_name"),
                 f.get("schema_name"), f.get("table_name"), "running", _now(),
                 f.get("requested_by"), f.get("correlation_id")),
            )
            self._conn.commit()
        return refresh_id

    def finish_refresh(self, refresh_id: str, status: str, **f: Any) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE profiling_metadata_refresh_run SET status=?, completed_at=?, "
                "objects_written=?, columns_written=?, error_code=?, safe_error_message=? "
                "WHERE refresh_id=?",
                (status, _now(), f.get("objects_written", 0), f.get("columns_written", 0),
                 f.get("error_code"), f.get("safe_error_message"), refresh_id),
            )
            self._conn.commit()

    def get_refresh(self, refresh_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM profiling_metadata_refresh_run WHERE refresh_id=?",
                (refresh_id,),
            ).fetchone()
        return dict(row) if row else None

    def recent_refreshes(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM profiling_metadata_refresh_run "
                "ORDER BY started_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    # -- upserts ---------------------------------------------------------
    def upsert_databases(self, connection_id: str, databases: list[dict[str, Any]]) -> int:
        ts = _now()
        with self._lock:
            for d in databases:
                self._conn.execute(
                    "INSERT INTO profiling_database_metadata "
                    "(connection_id, database_name, database_type, status, active_flag, "
                    " last_refreshed_at) VALUES (?,?,?,?,1,?) "
                    "ON CONFLICT(connection_id, database_name) DO UPDATE SET "
                    "status=excluded.status, active_flag=1, "
                    "last_refreshed_at=excluded.last_refreshed_at",
                    (connection_id, d["name"], d.get("database_type", "sql"),
                     d.get("status"), ts),
                )
            self._conn.commit()
        return len(databases)

    def upsert_objects_and_columns(
        self, connection_id: str, database_name: str,
        objects: list[dict[str, Any]], columns: list[dict[str, Any]],
    ) -> tuple[int, int]:
        ts = _now()
        schemas = {o["schema_name"] for o in objects}
        with self._lock:
            for s in schemas:
                self._conn.execute(
                    "INSERT INTO profiling_schema_metadata "
                    "(connection_id, database_name, schema_name, active_flag, last_refreshed_at) "
                    "VALUES (?,?,?,1,?) "
                    "ON CONFLICT(connection_id, database_name, schema_name) DO UPDATE SET "
                    "active_flag=1, last_refreshed_at=excluded.last_refreshed_at",
                    (connection_id, database_name, s, ts),
                )
            for o in objects:
                self._conn.execute(
                    "INSERT INTO profiling_object_metadata "
                    "(connection_id, database_name, schema_name, object_name, object_type, "
                    " estimated_row_count, column_count, eligible_for_profiling, "
                    " exclusion_reason, active_flag, last_refreshed_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,1,?) "
                    "ON CONFLICT(connection_id, database_name, schema_name, object_name) "
                    "DO UPDATE SET object_type=excluded.object_type, "
                    "estimated_row_count=excluded.estimated_row_count, "
                    "column_count=excluded.column_count, "
                    "eligible_for_profiling=excluded.eligible_for_profiling, "
                    "exclusion_reason=excluded.exclusion_reason, active_flag=1, "
                    "last_refreshed_at=excluded.last_refreshed_at",
                    (connection_id, database_name, o["schema_name"], o["name"],
                     o.get("object_type", "TABLE"), o.get("estimated_rows"),
                     o.get("column_count"), int(o.get("eligible_for_profiling", 1)),
                     o.get("exclusion_reason"), ts),
                )
            for c in columns:
                self._conn.execute(
                    "INSERT INTO profiling_column_metadata "
                    "(connection_id, database_name, schema_name, object_name, column_name, "
                    " ordinal_position, data_type, character_length, numeric_precision, "
                    " numeric_scale, nullable_flag, active_flag, last_refreshed_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,1,?) "
                    "ON CONFLICT(connection_id, database_name, schema_name, object_name, "
                    "column_name) DO UPDATE SET ordinal_position=excluded.ordinal_position, "
                    "data_type=excluded.data_type, character_length=excluded.character_length, "
                    "numeric_precision=excluded.numeric_precision, "
                    "numeric_scale=excluded.numeric_scale, "
                    "nullable_flag=excluded.nullable_flag, active_flag=1, "
                    "last_refreshed_at=excluded.last_refreshed_at",
                    (connection_id, database_name, c["schema_name"], c["table_name"],
                     c["column_name"], c.get("ordinal_position"), c.get("data_type"),
                     c.get("max_length"), c.get("precision"), c.get("scale"),
                     int(bool(c.get("nullable", True))), ts),
                )
            self._conn.commit()
        return len(objects), len(columns)

    # -- reads (what the UI/chat browse) ---------------------------------
    def _rows(self, sql: str, params: tuple) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def list_databases(self, connection_id: str) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT * FROM profiling_database_metadata WHERE connection_id=? AND active_flag=1 "
            "ORDER BY database_name", (connection_id,))

    def list_schemas(self, connection_id: str, database_name: str) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT * FROM profiling_schema_metadata WHERE connection_id=? AND database_name=? "
            "AND active_flag=1 ORDER BY schema_name", (connection_id, database_name))

    def list_objects(self, connection_id: str, database_name: str,
                     schema_name: str | None = None) -> list[dict[str, Any]]:
        if schema_name:
            return self._rows(
                "SELECT * FROM profiling_object_metadata WHERE connection_id=? AND "
                "database_name=? AND schema_name=? AND active_flag=1 ORDER BY object_name",
                (connection_id, database_name, schema_name))
        return self._rows(
            "SELECT * FROM profiling_object_metadata WHERE connection_id=? AND database_name=? "
            "AND active_flag=1 ORDER BY schema_name, object_name",
            (connection_id, database_name))

    def list_columns(self, connection_id: str, database_name: str, schema_name: str,
                     object_name: str) -> list[dict[str, Any]]:
        return self._rows(
            "SELECT * FROM profiling_column_metadata WHERE connection_id=? AND database_name=? "
            "AND schema_name=? AND object_name=? AND active_flag=1 ORDER BY ordinal_position",
            (connection_id, database_name, schema_name, object_name))

    def freshness(self, connection_id: str) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT MAX(last_refreshed_at) AS last_refreshed, COUNT(*) AS objects "
                "FROM profiling_object_metadata WHERE connection_id=?", (connection_id,)
            ).fetchone()
        return {"last_refreshed_at": row["last_refreshed"], "object_count": row["objects"]}

    def close(self) -> None:
        with self._lock:
            self._conn.close()

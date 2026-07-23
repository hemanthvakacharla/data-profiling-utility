"""LamLog SQLite store. Queryable persistence for the LamLog UI and dashboards.
Uses stdlib sqlite3 only."""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import fields
from pathlib import Path
from typing import Any

from .contract import LamLogEvent

_COLUMNS = [f.name for f in fields(LamLogEvent) if f.name != "extra"]

_CREATE = f"""
CREATE TABLE IF NOT EXISTS lamlog_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    {", ".join(f"{c} TEXT" for c in _COLUMNS)},
    extra TEXT
);
CREATE INDEX IF NOT EXISTS ix_ll_ts ON lamlog_events(timestamp_utc);
CREATE INDEX IF NOT EXISTS ix_ll_corr ON lamlog_events(correlation_id);
CREATE INDEX IF NOT EXISTS ix_ll_run ON lamlog_events(run_id);
CREATE INDEX IF NOT EXISTS ix_ll_level ON lamlog_events(level);
"""

# Filters the LamLog UI may pass -> exact-match columns.
_FILTERABLE = {
    "level", "event_type", "operation", "environment", "correlation_id",
    "request_id", "run_id", "user_id", "server", "database", "db_schema",
    "object_name", "status", "error_code",
}


class SQLiteStore:
    def __init__(self, path: str = ":memory:"):
        # check_same_thread=False + a lock so a single FastAPI app can share it.
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(_CREATE)
            self._conn.commit()

    def write(self, event: LamLogEvent) -> int:
        row = [getattr(event, c) for c in _COLUMNS]
        row.append(json.dumps(event.extra) if event.extra else None)
        placeholders = ", ".join("?" for _ in range(len(_COLUMNS) + 1))
        cols = ", ".join([*_COLUMNS, "extra"])
        with self._lock:
            cur = self._conn.execute(
                f"INSERT INTO lamlog_events ({cols}) VALUES ({placeholders})", row
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def query(
        self,
        filters: dict[str, Any] | None = None,
        text: str | None = None,
        start: str | None = None,
        end: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        for key, value in (filters or {}).items():
            if key in _FILTERABLE and value not in (None, ""):
                clauses.append(f"{key} = ?")
                params.append(value)
        if start:
            clauses.append("timestamp_utc >= ?")
            params.append(start)
        if end:
            clauses.append("timestamp_utc <= ?")
            params.append(end)
        if text:
            clauses.append("(operation LIKE ? OR event_type LIKE ? OR error_message_safe LIKE ?)")
            like = f"%{text}%"
            params.extend([like, like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            f"SELECT * FROM lamlog_events {where} "
            "ORDER BY id DESC LIMIT ? OFFSET ?"
        )
        params.extend([max(1, min(limit, 1000)), max(0, offset)])
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def summary(self, start: str | None = None) -> dict[str, Any]:
        """Aggregates for the home dashboard LamLog panel."""
        where, params = ("WHERE timestamp_utc >= ?", [start]) if start else ("", [])
        with self._lock:
            by_level = {
                r["level"]: r["n"]
                for r in self._conn.execute(
                    f"SELECT level, COUNT(*) n FROM lamlog_events {where} GROUP BY level", params
                ).fetchall()
            }
            top_errors = [
                {"error_category": r["error_category"], "count": r["n"]}
                for r in self._conn.execute(
                    f"SELECT error_category, COUNT(*) n FROM lamlog_events "
                    f"{where + (' AND' if where else 'WHERE')} error_category IS NOT NULL "
                    "GROUP BY error_category ORDER BY n DESC LIMIT 5",
                    params,
                ).fetchall()
            ]
        return {
            "errors": by_level.get("ERROR", 0) + by_level.get("CRITICAL", 0),
            "warnings": by_level.get("WARNING", 0),
            "by_level": by_level,
            "top_error_categories": top_errors,
        }

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["extra"] = json.loads(d["extra"]) if d.get("extra") else {}
        return d

    def close(self) -> None:
        with self._lock:
            self._conn.close()

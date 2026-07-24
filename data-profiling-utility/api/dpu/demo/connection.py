"""DemoConnection — a drop-in for FabricSqlConnection backed by the in-memory
synthetic catalog. It answers the exact queries the engine issues (connection
test, sys.databases, INFORMATION_SCHEMA.COLUMNS, sys.partitions, and the
SafeSampler TOP(n) query), so discovery AND profiling run unchanged on demo data."""

from __future__ import annotations

import re
from typing import Any

from .dataset import demo_catalog

_SAMPLE_RE = re.compile(
    r"TOP\s*\(\s*(\d+)\s*\).*?\[([^\]]+)\]\s+AS\s+val\s+FROM\s+\[([^\]]+)\]\.\[([^\]]+)\]",
    re.IGNORECASE | re.DOTALL,
)
# batched multi-column sampling: SELECT TOP (n) [c1], [c2] FROM [schema].[table]
_BATCH_RE = re.compile(
    r"TOP\s*\(\s*(\d+)\s*\)\s+(.+?)\s+FROM\s+\[([^\]]+)\]\.\[([^\]]+)\]\s*$",
    re.IGNORECASE | re.DOTALL,
)
_COL_RE = re.compile(r"\[([^\]]+)\]")


class DemoConnection:
    def __init__(self, database: str | None = None):
        self.catalog = demo_catalog()
        # default to the first demo database when connecting to "master"/none
        self.database = database if database in self.catalog else next(iter(self.catalog))
        self.closed = False

    def execute_query(self, query: str, parameters: tuple[Any, ...] | None = None
                      ) -> list[dict[str, Any]]:
        q = query.strip()
        if "@@VERSION" in q:
            return [{"version": "Demo SQL (in-memory) 1.0", "identity": "demo@lamresearch.com"}]
        if "sys.databases" in q:
            return [
                {"name": name, "status": db["status"], "read_only": int(db["read_only"])}
                for name, db in self.catalog.items()
            ]
        if "sys.partitions" in q:
            return [
                {"schema_name": s, "table_name": t, "row_count": len(rows)}
                for (s, t), rows in self.catalog[self.database]["tables"].items()
            ]
        if "INFORMATION_SCHEMA.COLUMNS" in q:
            return self._columns()
        m = _SAMPLE_RE.search(q)
        if m:
            n, col, schema, table = int(m.group(1)), m.group(2), m.group(3), m.group(4)
            rows = self.catalog[self.database]["tables"].get((schema, table), [])
            return [{"val": r[col]} for r in rows[:n] if r.get(col) is not None]
        b = _BATCH_RE.search(q)
        if b:
            n, cols_part, schema, table = int(b.group(1)), b.group(2), b.group(3), b.group(4)
            cols = _COL_RE.findall(cols_part)
            rows = self.catalog[self.database]["tables"].get((schema, table), [])
            return [{c: r.get(c) for c in cols} for r in rows[:n]]
        return []

    def _columns(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for (schema, table), rows in self.catalog[self.database]["tables"].items():
            if not rows:
                continue
            for pos, col in enumerate(rows[0].keys(), start=1):
                out.append({
                    "schema_name": schema, "table_name": table, "object_type": "BASE TABLE",
                    "column_name": col, "ordinal_position": pos, "data_type": "nvarchar",
                    "max_length": 255, "precision": None, "scale": None, "is_nullable": "YES",
                })
        return out

    def close(self) -> None:
        self.closed = True

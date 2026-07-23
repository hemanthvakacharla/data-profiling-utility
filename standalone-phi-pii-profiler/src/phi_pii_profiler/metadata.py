"""Metadata discovery via INFORMATION_SCHEMA. This phase reads catalog metadata
only — it never retrieves column values."""

from __future__ import annotations

from fnmatch import fnmatch
from typing import Any, Protocol

from .config import AppConfig
from .exceptions import MetadataError
from .models import ColumnMetadata
from .safe_logging import get_logger

_logger = get_logger(__name__)

_COLUMNS_QUERY = (
    "SELECT c.TABLE_SCHEMA AS schema_name, c.TABLE_NAME AS table_name, "
    "t.TABLE_TYPE AS object_type, c.COLUMN_NAME AS column_name, "
    "c.ORDINAL_POSITION AS ordinal_position, c.DATA_TYPE AS data_type, "
    "c.CHARACTER_MAXIMUM_LENGTH AS max_length, c.NUMERIC_PRECISION AS precision, "
    "c.NUMERIC_SCALE AS scale, c.IS_NULLABLE AS is_nullable "
    "FROM INFORMATION_SCHEMA.COLUMNS c "
    "JOIN INFORMATION_SCHEMA.TABLES t "
    "ON c.TABLE_SCHEMA = t.TABLE_SCHEMA AND c.TABLE_NAME = t.TABLE_NAME "
    "ORDER BY c.TABLE_SCHEMA, c.TABLE_NAME, c.ORDINAL_POSITION"
)

_ROWCOUNT_QUERY = (
    "SELECT s.name AS schema_name, t.name AS table_name, SUM(p.rows) AS row_count "
    "FROM sys.tables t JOIN sys.schemas s ON t.schema_id = s.schema_id "
    "JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1) "
    "GROUP BY s.name, t.name"
)


class _Conn(Protocol):
    def execute_query(
        self, query: str, parameters: tuple[Any, ...] | None = None
    ) -> list[dict[str, Any]]: ...


def _matches_any(name: str, patterns: list[str]) -> bool:
    return any(fnmatch(name.lower(), p.lower()) for p in patterns)


class MetadataDiscovery:
    def __init__(self, connection: _Conn, config: AppConfig):
        self.conn = connection
        self.config = config

    def _row_counts(self) -> dict[tuple[str, str], int]:
        try:
            rows = self.conn.execute_query(_ROWCOUNT_QUERY)
        except Exception:  # best-effort; row counts are optional
            return {}
        return {
            (r["schema_name"], r["table_name"]): int(r["row_count"] or 0)
            for r in rows
            if r.get("row_count") is not None
        }

    def _included(self, schema: str, table: str, object_type: str) -> bool:
        sc = self.config.scan
        if object_type == "VIEW" and not sc.include_views:
            return False
        if _matches_any(schema, sc.exclude_schemas):
            return False
        if not _matches_any(schema, sc.include_schemas):
            return False
        if sc.exclude_tables and _matches_any(table, sc.exclude_tables):
            return False
        if not _matches_any(table, sc.include_tables):
            return False
        return True

    def discover_columns(self) -> list[ColumnMetadata]:
        try:
            rows = self.conn.execute_query(_COLUMNS_QUERY)
        except Exception as exc:
            raise MetadataError(f"metadata discovery failed ({type(exc).__name__})") from exc

        counts = self._row_counts()
        out: list[ColumnMetadata] = []
        for r in rows:
            object_type = "VIEW" if str(r.get("object_type", "")).upper() == "VIEW" else "BASE TABLE"
            schema, table = r["schema_name"], r["table_name"]
            if not self._included(schema, table, object_type):
                continue
            out.append(
                ColumnMetadata(
                    schema_name=schema,
                    table_name=table,
                    object_type=object_type,
                    column_name=r["column_name"],
                    ordinal_position=int(r["ordinal_position"]),
                    data_type=str(r["data_type"]),
                    max_length=(int(r["max_length"]) if r.get("max_length") is not None else None),
                    precision=(int(r["precision"]) if r.get("precision") is not None else None),
                    scale=(int(r["scale"]) if r.get("scale") is not None else None),
                    nullable=str(r.get("is_nullable", "YES")).upper() == "YES",
                    estimated_table_rows=counts.get((schema, table)),
                )
            )
        _logger.info("Discovered %d columns after scope filtering", len(out))
        return out

"""Safe, bounded column sampling. Never SELECT *, never reads an entire table,
never stores raw samples. Every query uses validated bracket-quoted identifiers
and a hard TOP(n) row cap."""

from __future__ import annotations

from typing import Any, Protocol

from .config import AppConfig
from .models import ColumnMetadata
from .query_guard import quote_identifier
from .safe_logging import get_logger

_logger = get_logger(__name__)


class _Conn(Protocol):
    def execute_query(
        self, query: str, parameters: tuple[Any, ...] | None = None
    ) -> list[dict[str, Any]]: ...


class SafeSampler:
    def __init__(self, connection: _Conn, config: AppConfig, exclusions: dict[str, Any]):
        self.conn = connection
        self.config = config
        exc = exclusions or {}
        self.never_types = {t.lower() for t in exc.get("never_sample_types", [])}
        self.exclude_substrings = [s.lower() for s in exc.get("exclude_column_substrings", [])]
        self.exclude_columns = {s.lower() for s in exc.get("exclude_columns", [])}

    def should_sample(self, meta: ColumnMetadata) -> bool:
        if not self.config.sampling.enabled:
            return False
        if meta.data_type.lower() in self.never_types:
            return False
        fqn = f"{meta.schema_name}.{meta.table_name}.{meta.column_name}".lower()
        if fqn in self.exclude_columns:
            return False
        if any(sub in meta.column_name.lower() for sub in self.exclude_substrings):
            return False
        return True

    def _build_query(self, meta: ColumnMetadata, n: int) -> str:
        schema = quote_identifier(meta.schema_name)
        table = quote_identifier(meta.table_name)
        col = quote_identifier(meta.column_name)
        # TOP (n) with a validated integer literal; explicit column; NOT NULL filter.
        return f"SELECT TOP ({int(n)}) {col} AS val FROM {schema}.{table} WHERE {col} IS NOT NULL"

    def sample_column(self, meta: ColumnMetadata, rows: int | None = None) -> list[str | None]:
        s = self.config.sampling
        n = min(int(rows or s.default_rows), s.maximum_rows)
        query = self._build_query(meta, n)
        result = self.conn.execute_query(query)
        max_len = s.maximum_text_length
        values: list[str | None] = []
        for r in result:
            v = r.get("val")
            if v is None:
                continue
            sv = str(v)
            if len(sv) > max_len:  # bound text length brought into memory
                sv = sv[:max_len]
            values.append(sv)
        _logger.info(
            "Sampled %d values for column %s.%s.%s",
            len(values), meta.schema_name, meta.table_name, meta.column_name,
        )
        return values

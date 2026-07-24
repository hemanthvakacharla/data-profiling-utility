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

    def _build_table_query(self, metas: list[ColumnMetadata], n: int) -> str:
        """One query for several columns. NOTE: no NOT NULL filter — nulls must be
        preserved so null_percentage is accurate (filtering made it always ~0)."""
        schema = quote_identifier(metas[0].schema_name)
        table = quote_identifier(metas[0].table_name)
        cols = ", ".join(quote_identifier(m.column_name) for m in metas)
        return f"SELECT TOP ({int(n)}) {cols} FROM {schema}.{table}"

    def sample_table(
        self, metas: list[ColumnMetadata], rows: int | None = None
    ) -> dict[str, list[str | None]]:
        """Sample many columns with FEW queries instead of one query per column.

        A wide table used to cost one round trip per column (200 columns = 200
        queries -> timeouts). Columns are batched by sampling.maximum_columns_per_query.
        Returns {column_name: values}; skipped columns are absent.
        """
        s = self.config.sampling
        n = min(int(rows or s.default_rows), s.maximum_rows)
        eligible = [m for m in metas if self.should_sample(m)]
        out: dict[str, list[str | None]] = {}
        if not eligible:
            return out

        batch_size = max(1, int(s.maximum_columns_per_query))
        for i in range(0, len(eligible), batch_size):
            batch = eligible[i : i + batch_size]
            query = self._build_table_query(batch, n)
            try:
                result = self.conn.execute_query(query)
            except Exception:
                # Fall back to per-column so ONE bad column can't lose the batch.
                recovered = 0
                for m in batch:
                    try:
                        out[m.column_name] = self.sample_column(m, n)
                        recovered += 1
                    except Exception:
                        _logger.warning(
                            "Skipped column %s.%s.%s (sampling failed)",
                            m.schema_name, m.table_name, m.column_name,
                        )
                if recovered == 0:
                    # Nothing in the batch could be read: the table (or the
                    # connection) is unusable. Surface it so the caller marks
                    # this table failed instead of silently returning empty
                    # results and hiding a real outage.
                    raise
                continue
            for m in batch:
                values: list[str | None] = []
                for row in result:
                    v = row.get(m.column_name)
                    if v is None:
                        values.append(None)  # preserve nulls
                    else:
                        sv = str(v)
                        values.append(sv[: s.maximum_text_length])
                out[m.column_name] = values
        _logger.info(
            "Sampled %d columns of %s.%s using %d queries",
            len(out), metas[0].schema_name, metas[0].table_name,
            (len(eligible) + batch_size - 1) // batch_size,
        )
        return out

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

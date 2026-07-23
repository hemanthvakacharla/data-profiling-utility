"""Database / schema / object discovery. Reuses the standalone engine's tested
MetadataDiscovery (INFORMATION_SCHEMA, guarded queries, scope filtering)."""

from __future__ import annotations

from collections import defaultdict

from ..connections.factory import ConnectionLike
from ..lamlog import EventType, LamLog
from .models import DatabaseInfo, ObjectInfo, SchemaInfo

_DATABASES_QUERY = (
    "SELECT name AS name, state_desc AS status, is_read_only AS read_only "
    "FROM sys.databases WHERE database_id > 4 ORDER BY name"
)


def list_databases(conn: ConnectionLike, lamlog: LamLog, correlation_id: str,
                   server: str, user_id: str | None = None) -> list[DatabaseInfo]:
    lamlog.info(EventType.DATABASE_DISCOVERY_STARTED, "list-databases",
                correlation_id=correlation_id, server=server, user_id=user_id)
    rows = conn.execute_query(_DATABASES_QUERY)
    dbs = [
        DatabaseInfo(name=r["name"], status=r.get("status"),
                     read_only=bool(r.get("read_only")))
        for r in rows
    ]
    lamlog.info(EventType.DATABASE_DISCOVERY_COMPLETED, "list-databases",
                correlation_id=correlation_id, server=server, objects_completed=len(dbs),
                user_id=user_id)
    return dbs


def list_objects(conn: ConnectionLike, lamlog: LamLog, correlation_id: str,
                 server: str, database: str, include_views: bool = True,
                 user_id: str | None = None) -> tuple[list[SchemaInfo], list[ObjectInfo]]:
    """Enumerate tables/views + column counts by reusing MetadataDiscovery."""
    from phi_pii_profiler.config import AppConfig
    from phi_pii_profiler.metadata import MetadataDiscovery

    lamlog.info(EventType.SCHEMA_DISCOVERY_STARTED, "list-objects",
                correlation_id=correlation_id, server=server, database=database, user_id=user_id)
    cfg = AppConfig()
    cfg.scan.include_views = include_views
    columns = MetadataDiscovery(conn, cfg).discover_columns()

    agg: dict[tuple[str, str, str], dict] = defaultdict(lambda: {"cols": 0, "rows": None})
    for c in columns:
        key = (c.schema_name, c.table_name, c.object_type)
        agg[key]["cols"] += 1
        if c.estimated_table_rows is not None:
            agg[key]["rows"] = c.estimated_table_rows

    objects = [
        ObjectInfo(
            schema_name=schema, name=table,
            object_type="VIEW" if otype == "VIEW" else "TABLE",
            column_count=info["cols"], estimated_rows=info["rows"],
        )
        for (schema, table, otype), info in sorted(agg.items())
    ]

    schema_counts: dict[str, dict[str, int]] = defaultdict(lambda: {"t": 0, "v": 0})
    for o in objects:
        schema_counts[o.schema_name]["v" if o.object_type == "VIEW" else "t"] += 1
    schemas = [
        SchemaInfo(name=name, table_count=c["t"], view_count=c["v"])
        for name, c in sorted(schema_counts.items())
    ]
    lamlog.info(EventType.SCHEMA_DISCOVERY_COMPLETED, "list-objects",
                correlation_id=correlation_id, server=server, database=database,
                objects_completed=len(objects), user_id=user_id)
    return schemas, objects

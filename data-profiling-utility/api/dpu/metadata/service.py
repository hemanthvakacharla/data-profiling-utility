"""Metadata refresh service.

Reads ONLY catalog metadata (sys.databases / INFORMATION_SCHEMA) from the source
and writes it into the local cache. It never reads table contents.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..connections.models import ConnectionRequest
from ..discovery.service import list_databases, list_objects
from ..lamlog import EventType, LamLog, safe_error
from .store import MetadataStore

# schemas we never surface for profiling
_EXCLUDED_SCHEMAS = {"sys", "information_schema", "guest", "db_owner"}


def _eligibility(obj: dict[str, Any]) -> tuple[bool, str | None]:
    if obj["schema_name"].lower() in _EXCLUDED_SCHEMAS:
        return False, "system schema"
    if obj.get("object_type") == "VIEW":
        return True, None
    return True, None


def refresh_metadata(
    store: MetadataStore,
    lamlog: LamLog,
    connection_factory,
    settings,
    connection_id: str,
    server: str,
    database: str | None,
    correlation_id: str,
    user_id: str | None = None,
    refresh_id: str | None = None,
) -> dict[str, Any]:
    """Refresh cached metadata. scope = all databases, or one database."""
    scope = "database" if database else "connection"
    refresh_id = refresh_id or store.start_refresh(
        connection_id, scope, database_name=database,
        requested_by=user_id, correlation_id=correlation_id,
    )
    lamlog.info(EventType.DATABASE_DISCOVERY_STARTED, "metadata-refresh",
                correlation_id=correlation_id, server=server, database=database,
                user_id=user_id, phase="refresh_started")
    objects_written = columns_written = 0
    try:
        # 1) databases
        conn = connection_factory(
            ConnectionRequest(server=server, database=database or "master",
                              auth_mode="entra_mfa"), settings)
        try:
            dbs = list_databases(conn, lamlog, correlation_id, server, user_id)
            store.upsert_databases(connection_id, [d.model_dump() for d in dbs])
        finally:
            _close(conn)

        targets = [database] if database else [d.name for d in dbs]

        # 2) objects + columns per database (metadata only)
        for db in targets:
            dconn = connection_factory(
                ConnectionRequest(server=server, database=db, auth_mode="entra_mfa"), settings)
            try:
                _schemas, objs = list_objects(dconn, lamlog, correlation_id, server, db,
                                              include_views=True, user_id=user_id)
                obj_rows, col_rows = [], []
                for o in objs:
                    d = o.model_dump()
                    eligible, reason = _eligibility(d)
                    d["eligible_for_profiling"] = eligible
                    d["exclusion_reason"] = reason
                    obj_rows.append(d)
                # column metadata comes from the same INFORMATION_SCHEMA read
                from phi_pii_profiler.config import AppConfig
                from phi_pii_profiler.metadata import MetadataDiscovery

                cfg = AppConfig()
                cfg.scan.include_views = True
                for c in MetadataDiscovery(dconn, cfg).discover_columns():
                    col_rows.append(c.model_dump())
                o_n, c_n = store.upsert_objects_and_columns(connection_id, db, obj_rows, col_rows)
                objects_written += o_n
                columns_written += c_n
            finally:
                _close(dconn)

        store.finish_refresh(refresh_id, "completed",
                             objects_written=objects_written, columns_written=columns_written)
        lamlog.info(EventType.DATABASE_DISCOVERY_COMPLETED, "metadata-refresh",
                    correlation_id=correlation_id, server=server, database=database,
                    objects_completed=objects_written, status="completed", user_id=user_id)
    except Exception as exc:
        _cat, msg = safe_error(exc)
        store.finish_refresh(refresh_id, "failed",
                             error_code="METADATA_REFRESH_FAILED", safe_error_message=msg)
        lamlog.error(EventType.DATABASE_DISCOVERY_FAILED, "metadata-refresh", error=exc,
                     correlation_id=correlation_id, server=server, database=database,
                     error_code="METADATA_REFRESH_FAILED")
    return store.get_refresh(refresh_id) or {"refresh_id": refresh_id}


def staleness_hours(last_refreshed_at: str | None) -> float | None:
    if not last_refreshed_at:
        return None
    try:
        ts = datetime.fromisoformat(last_refreshed_at)
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - ts).total_seconds() / 3600.0


def _close(conn) -> None:
    try:
        conn.close()
    except Exception:
        pass

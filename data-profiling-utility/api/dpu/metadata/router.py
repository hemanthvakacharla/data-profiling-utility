"""Cached-metadata routes: browse databases/schemas/tables/columns offline,
plus explicit refresh. These serve from the LOCAL cache — no source query per click."""

from __future__ import annotations

import threading

from fastapi import APIRouter, Depends, Query, Request

from ..auth.models import AuthUser
from ..lamlog import LamLog
from ..web.deps import get_correlation_id, get_lamlog, require_user
from ..web.envelope import ApiError, ErrorCode, ok
from .service import refresh_metadata, staleness_hours

router = APIRouter(prefix="/api/metadata", tags=["metadata"])
DEFAULT_CONNECTION = "default"

# metadata older than this is flagged stale in the UI
STALE_AFTER_HOURS = 24.0


@router.get("/databases")
def databases(request: Request, connection_id: str = DEFAULT_CONNECTION,
              user: AuthUser = Depends(require_user),
              correlation_id: str = Depends(get_correlation_id)):
    store = request.app.state.metadata_store
    rows = store.list_databases(connection_id)
    return ok({"databases": rows, "count": len(rows),
               **_freshness(store, connection_id)}, correlation_id)


@router.get("/schemas")
def schemas(request: Request, database: str = Query(..., min_length=1),
            connection_id: str = DEFAULT_CONNECTION,
            user: AuthUser = Depends(require_user),
            correlation_id: str = Depends(get_correlation_id)):
    store = request.app.state.metadata_store
    rows = store.list_schemas(connection_id, database)
    return ok({"schemas": rows, "count": len(rows),
               **_freshness(store, connection_id)}, correlation_id)


@router.get("/tables")
def tables(request: Request, database: str = Query(..., min_length=1),
           schema: str | None = None, connection_id: str = DEFAULT_CONNECTION,
           user: AuthUser = Depends(require_user),
           correlation_id: str = Depends(get_correlation_id)):
    store = request.app.state.metadata_store
    rows = store.list_objects(connection_id, database, schema)
    return ok({"tables": rows, "count": len(rows),
               **_freshness(store, connection_id)}, correlation_id)


@router.get("/columns")
def columns(request: Request, database: str = Query(..., min_length=1),
            schema: str = Query(..., min_length=1), table: str = Query(..., min_length=1),
            connection_id: str = DEFAULT_CONNECTION,
            user: AuthUser = Depends(require_user),
            correlation_id: str = Depends(get_correlation_id)):
    store = request.app.state.metadata_store
    rows = store.list_columns(connection_id, database, schema, table)
    if not rows:
        raise ApiError(ErrorCode.METADATA_RETRIEVAL_FAILED,
                       f"No cached columns for {database}.{schema}.{table}. Refresh metadata.",
                       http_status=404)
    return ok({"columns": rows, "count": len(rows)}, correlation_id)


@router.get("/freshness")
def freshness(request: Request, connection_id: str = DEFAULT_CONNECTION,
              user: AuthUser = Depends(require_user),
              correlation_id: str = Depends(get_correlation_id)):
    store = request.app.state.metadata_store
    return ok({**_freshness(store, connection_id),
               "recent_refreshes": store.recent_refreshes(10)}, correlation_id)


@router.post("/refresh")
def refresh(request: Request, server: str = Query(..., min_length=1),
            database: str | None = None, connection_id: str = DEFAULT_CONNECTION,
            wait: bool = False,
            user: AuthUser = Depends(require_user),
            lamlog: LamLog = Depends(get_lamlog),
            correlation_id: str = Depends(get_correlation_id)):
    """Refresh cached metadata from the source (metadata only, no data scan)."""
    store = request.app.state.metadata_store
    factory = request.app.state.connection_factory
    settings = request.app.state.settings
    refresh_id = store.start_refresh(connection_id, "database" if database else "connection",
                                     database_name=database, requested_by=user.user_id,
                                     correlation_id=correlation_id)
    args = (store, lamlog, factory, settings, connection_id, server, database,
            correlation_id, user.user_id, refresh_id)
    if wait:  # synchronous (small sources / tests)
        refresh_metadata(*args)
        return ok(store.get_refresh(refresh_id), correlation_id)
    threading.Thread(target=refresh_metadata, args=args, daemon=True).start()
    return ok(store.get_refresh(refresh_id), correlation_id)


@router.get("/refresh/{refresh_id}")
def refresh_status(refresh_id: str, request: Request,
                   user: AuthUser = Depends(require_user),
                   correlation_id: str = Depends(get_correlation_id)):
    rec = request.app.state.metadata_store.get_refresh(refresh_id)
    if not rec:
        raise ApiError(ErrorCode.METADATA_RETRIEVAL_FAILED, "Refresh not found", http_status=404)
    return ok(rec, correlation_id)


def _freshness(store, connection_id: str) -> dict:
    f = store.freshness(connection_id)
    hours = staleness_hours(f.get("last_refreshed_at"))
    return {
        "last_refreshed_at": f.get("last_refreshed_at"),
        "stale": bool(hours is None or hours > STALE_AFTER_HOURS),
        "age_hours": round(hours, 2) if hours is not None else None,
    }

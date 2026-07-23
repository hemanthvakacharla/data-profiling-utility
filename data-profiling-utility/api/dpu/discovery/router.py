"""Discovery routes: databases, schemas + objects."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from ..auth.models import AuthUser
from ..connections.models import ConnectionRequest
from ..lamlog import EventType, LamLog
from ..web.deps import get_correlation_id, get_lamlog, require_user
from ..web.envelope import ApiError, ErrorCode, ok
from .service import list_databases, list_objects

router = APIRouter(prefix="/api", tags=["discovery"])


def _connect(request: Request, server: str, database: str | None, lamlog: LamLog, cid: str):
    req = ConnectionRequest(server=server, database=database, auth_mode="entra_mfa")
    try:
        return request.app.state.connection_factory(req, request.app.state.settings)
    except ApiError:
        raise
    except Exception as exc:
        lamlog.error(EventType.DATABASE_DISCOVERY_FAILED, "connect", error=exc,
                     correlation_id=cid, server=server)
        raise ApiError(ErrorCode.CONNECTION_FAILED, "Could not open a connection") from exc


@router.get("/databases")
def databases(request: Request, server: str = Query(..., min_length=1),
              user: AuthUser = Depends(require_user),
              lamlog: LamLog = Depends(get_lamlog),
              correlation_id: str = Depends(get_correlation_id)):
    conn = _connect(request, server, "master", lamlog, correlation_id)
    try:
        dbs = list_databases(conn, lamlog, correlation_id, server, user.user_id)
    except ApiError:
        raise
    except Exception as exc:
        lamlog.error(EventType.DATABASE_DISCOVERY_FAILED, "databases", error=exc,
                     correlation_id=correlation_id, server=server)
        raise ApiError(ErrorCode.METADATA_RETRIEVAL_FAILED, "Could not list databases") from exc
    finally:
        _safe_close(conn)
    return ok({"databases": [d.model_dump() for d in dbs]}, correlation_id)


@router.get("/objects")
def objects(request: Request, server: str = Query(..., min_length=1),
            database: str = Query(..., min_length=1),
            include_views: bool = True,
            user: AuthUser = Depends(require_user),
            lamlog: LamLog = Depends(get_lamlog),
            correlation_id: str = Depends(get_correlation_id)):
    conn = _connect(request, server, database, lamlog, correlation_id)
    try:
        schemas, objs = list_objects(conn, lamlog, correlation_id, server, database,
                                     include_views, user.user_id)
    except ApiError:
        raise
    except Exception as exc:
        lamlog.error(EventType.OBJECT_METADATA_FAILED, "objects", error=exc,
                     correlation_id=correlation_id, server=server, database=database)
        raise ApiError(ErrorCode.METADATA_RETRIEVAL_FAILED, "Could not list objects") from exc
    finally:
        _safe_close(conn)
    return ok(
        {"schemas": [s.model_dump() for s in schemas],
         "objects": [o.model_dump() for o in objs]},
        correlation_id,
    )


def _safe_close(conn) -> None:
    try:
        conn.close()
    except Exception:
        pass

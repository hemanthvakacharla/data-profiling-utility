"""LamLog UI API: permission-controlled event search + dashboard summary."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ...auth.models import AuthUser
from ...lamlog import EventType, LamLog
from ..deps import get_correlation_id, get_lamlog, require_user
from ..envelope import ok

router = APIRouter(prefix="/api/lamlog", tags=["lamlog"])


@router.get("")
def query_events(
    level: str | None = None,
    event_type: str | None = None,
    correlation_id_filter: str | None = None,
    run_id: str | None = None,
    server: str | None = None,
    database: str | None = None,
    status: str | None = None,
    error_code: str | None = None,
    text: str | None = None,
    start: str | None = None,
    end: str | None = None,
    limit: int = 100,
    offset: int = 0,
    user: AuthUser = Depends(require_user),
    lamlog: LamLog = Depends(get_lamlog),
    correlation_id: str = Depends(get_correlation_id),
):
    filters = {
        "level": level, "event_type": event_type, "correlation_id": correlation_id_filter,
        "run_id": run_id, "server": server, "database": database, "status": status,
        "error_code": error_code,
    }
    events = lamlog.query(filters=filters, text=text, start=start, end=end,
                          limit=limit, offset=offset)
    lamlog.info(EventType.HEALTH_CHECK, "lamlog-query", correlation_id=correlation_id,
                user_id=user.user_id, records_evaluated=len(events))
    return ok({"events": events, "count": len(events), "availability": lamlog.status()},
              correlation_id)


@router.get("/summary")
def summary(start: str | None = None,
            user: AuthUser = Depends(require_user),
            lamlog: LamLog = Depends(get_lamlog),
            correlation_id: str = Depends(get_correlation_id)):
    return ok(lamlog.summary(start), correlation_id)

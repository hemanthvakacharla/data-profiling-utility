"""Health + LamLog availability."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from ...lamlog import EventType, LamLog
from ..deps import get_correlation_id, get_lamlog
from ..envelope import ok

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/healthz")
def healthz(request: Request, correlation_id: str = Depends(get_correlation_id),
            lamlog: LamLog = Depends(get_lamlog)):
    settings = request.app.state.settings
    lamlog.info(EventType.HEALTH_CHECK, "healthz", correlation_id=correlation_id)
    return ok(
        {
            "status": "ok",
            "app": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
            "lamlog": lamlog.status(),
        },
        correlation_id,
    )

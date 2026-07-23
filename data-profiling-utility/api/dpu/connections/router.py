"""Connection routes: Test Connection."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from ..auth.models import AuthUser
from ..lamlog import EventType, LamLog
from ..web.deps import get_correlation_id, get_lamlog, require_user
from ..web.envelope import ApiError, ErrorCode, ok
from .models import ConnectionRequest
from .service import test_connection

router = APIRouter(prefix="/api/connections", tags=["connections"])


@router.post("/test")
def test(req: ConnectionRequest, request: Request,
         user: AuthUser = Depends(require_user),
         lamlog: LamLog = Depends(get_lamlog),
         correlation_id: str = Depends(get_correlation_id)):
    lamlog.info(EventType.SERVER_SELECTED, "test", correlation_id=correlation_id,
                server=req.server, user_id=user.user_id)
    try:
        conn = request.app.state.connection_factory(req, request.app.state.settings)
    except ApiError:
        raise
    except Exception as exc:
        lamlog.error(EventType.CONNECTION_TEST_FAILED, "test", error=exc,
                     correlation_id=correlation_id, server=req.server)
        raise ApiError(ErrorCode.CONNECTION_FAILED, "Could not open a connection") from exc
    result = test_connection(conn, req, lamlog, correlation_id, user.user_id)
    return ok(result.model_dump(), correlation_id)

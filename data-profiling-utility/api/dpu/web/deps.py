"""FastAPI dependencies: settings, LamLog, correlation ID, current user, RBAC."""

from __future__ import annotations

from fastapi import Depends, Request

from ..auth.models import AuthUser
from ..auth.session import COOKIE_NAME
from ..config import Settings
from ..lamlog import EventType, LamLog
from .envelope import ApiError, ErrorCode


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_lamlog(request: Request) -> LamLog:
    return request.app.state.lamlog


def get_correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "unknown")


def get_current_user(request: Request) -> AuthUser | None:
    sm = request.app.state.session_manager
    return sm.read(request.cookies.get(COOKIE_NAME))


def require_user(
    request: Request,
    user: AuthUser | None = Depends(get_current_user),
    lamlog: LamLog = Depends(get_lamlog),
    correlation_id: str = Depends(get_correlation_id),
) -> AuthUser:
    if user is None:
        lamlog.warning(EventType.AUTHORIZATION_DENIED, "require_user",
                       correlation_id=correlation_id, status="denied")
        raise ApiError(ErrorCode.AUTHENTICATION_REQUIRED, "Sign in required")
    # make identity available to LamLog for the rest of the request
    request.state.user = user
    return user


def require_role(role: str):
    def _dep(user: AuthUser = Depends(require_user),
             lamlog: LamLog = Depends(get_lamlog),
             correlation_id: str = Depends(get_correlation_id)) -> AuthUser:
        if not user.has_role(role):
            lamlog.warning(EventType.AUTHORIZATION_DENIED, "require_role",
                           correlation_id=correlation_id, user_id=user.user_id, status="denied")
            raise ApiError(ErrorCode.AUTHORIZATION_FAILED, f"Role '{role}' required")
        return user

    return _dep

"""Authentication routes: Entra sign-in (Auth Code + PKCE), dev bypass, session."""

from __future__ import annotations

import base64
import os
import secrets

from fastapi import APIRouter, Depends, Request, Response

from ..lamlog import EventType, LamLog
from ..web.deps import get_correlation_id, get_current_user, get_lamlog, get_settings
from ..web.envelope import ApiError, ErrorCode, ok
from .entra import EntraClient
from .models import AuthUser
from .session import COOKIE_NAME

router = APIRouter(prefix="/api/auth", tags=["auth"])
_PENDING: dict[str, str] = {}  # state -> pkce_verifier (in-memory; single-node dev)


def _set_session_cookie(response: Response, request: Request, user: AuthUser) -> None:
    token = request.app.state.session_manager.issue(user)
    settings = request.app.state.settings
    response.set_cookie(
        COOKIE_NAME, token, httponly=True, samesite="lax",
        secure=settings.is_prod(), max_age=request.app.state.session_manager.max_age,
    )


@router.get("/status")
def auth_status(request: Request, correlation_id: str = Depends(get_correlation_id),
                user: AuthUser | None = Depends(get_current_user)):
    settings = request.app.state.settings
    entra = EntraClient(settings)
    return ok(
        {
            "authenticated": user is not None,
            "user": user.model_dump() if user else None,
            "entraConfigured": entra.configured,
            "devAuthEnabled": settings.dev_auth_enabled and not settings.is_prod(),
        },
        correlation_id,
    )


@router.get("/me")
def me(correlation_id: str = Depends(get_correlation_id),
       user: AuthUser | None = Depends(get_current_user)):
    if user is None:
        raise ApiError(ErrorCode.AUTHENTICATION_REQUIRED, "Not signed in")
    return ok(user.model_dump(), correlation_id)


@router.get("/login")
def login(request: Request, correlation_id: str = Depends(get_correlation_id),
          lamlog: LamLog = Depends(get_lamlog)):
    """Begin sign-in. Returns the Microsoft authorization URL to redirect to."""
    settings = request.app.state.settings
    lamlog.info(EventType.SIGN_IN_INITIATED, "login", correlation_id=correlation_id)
    entra = EntraClient(settings)
    if not entra.configured:
        raise ApiError(ErrorCode.MFA_REQUIRED,
                       "Microsoft Entra ID is not configured on this environment")
    state = secrets.token_urlsafe(24)
    verifier = base64.urlsafe_b64encode(os.urandom(48)).decode("ascii").rstrip("=")
    _PENDING[state] = verifier
    lamlog.info(EventType.MFA_INITIATED, "login", correlation_id=correlation_id)
    return ok({"authorizationUrl": entra.build_auth_url(state, verifier)}, correlation_id)


@router.get("/callback")
def callback(request: Request, response: Response, code: str = "", state: str = "",
             error: str = "", correlation_id: str = Depends(get_correlation_id),
             lamlog: LamLog = Depends(get_lamlog)):
    """OAuth redirect target: exchange the code for identity, set session."""
    settings = request.app.state.settings
    if error:
        lamlog.warning(EventType.MFA_DENIED, "callback", correlation_id=correlation_id,
                       status="denied", error_code=ErrorCode.MFA_REQUIRED.value)
        raise ApiError(ErrorCode.MFA_REQUIRED, "Sign-in was cancelled or denied")
    verifier = _PENDING.pop(state, None)
    if verifier is None:
        raise ApiError(ErrorCode.AUTHENTICATION_REQUIRED, "Invalid or expired sign-in state")
    try:
        user = EntraClient(settings).exchange_code(code, verifier)
    except ApiError:
        raise
    except Exception as exc:
        lamlog.error(EventType.AUTH_FAILED, "callback", error=exc,
                     correlation_id=correlation_id, error_code=ErrorCode.MFA_REQUIRED.value)
        raise ApiError(ErrorCode.MFA_REQUIRED, "Authentication failed") from exc
    _set_session_cookie(response, request, user)
    lamlog.info(EventType.AUTH_SUCCEEDED, "callback", correlation_id=correlation_id,
                user_id=user.user_id, auth_method=user.auth_method, status="success")
    return ok(user.model_dump(), correlation_id)


@router.post("/dev-login")
def dev_login(request: Request, response: Response,
              correlation_id: str = Depends(get_correlation_id),
              lamlog: LamLog = Depends(get_lamlog)):
    """Development-only sign-in. Disabled in prod and when dev_auth_enabled is off."""
    settings = request.app.state.settings
    if settings.is_prod() or not settings.dev_auth_enabled:
        raise ApiError(ErrorCode.AUTHORIZATION_FAILED, "Dev auth is disabled")
    user = AuthUser(user_id="dev.user@lamresearch.com", display_name="Dev User",
                    email="dev.user@lamresearch.com", roles=["profiler", "admin"],
                    auth_method="dev")
    _set_session_cookie(response, request, user)
    lamlog.info(EventType.AUTH_SUCCEEDED, "dev-login", correlation_id=correlation_id,
                user_id=user.user_id, auth_method="dev", status="success")
    return ok(user.model_dump(), correlation_id)


@router.post("/logout")
def logout(request: Request, response: Response,
           correlation_id: str = Depends(get_correlation_id),
           lamlog: LamLog = Depends(get_lamlog),
           user: AuthUser | None = Depends(get_current_user)):
    response.delete_cookie(COOKIE_NAME)
    if user:
        lamlog.info(EventType.USER_SIGNED_OUT, "logout", correlation_id=correlation_id,
                    user_id=user.user_id, status="success")
    return ok({"signedOut": True}, correlation_id)

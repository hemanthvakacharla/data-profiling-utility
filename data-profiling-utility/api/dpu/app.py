"""FastAPI application factory. Wires LamLog, correlation IDs, security headers,
a consistent error envelope, and the routers for auth, connections, discovery,
health, and LamLog."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .auth.router import router as auth_router
from .auth.session import SessionManager
from .chat.router import router as chat_router
from .config import Settings, get_settings
from .connections.factory import default_connection_factory
from .connections.router import router as connections_router
from .discovery.router import router as discovery_router
from .lamlog import EventType, LamLog, SQLiteStore, new_correlation_id
from .metadata.router import router as metadata_router
from .metadata.store import MetadataStore
from .profiling.router import router as profiling_router
from .profiling.results_store import ResultsStore
from .profiling.store import RunStore
from .web.envelope import ApiError, ErrorCode, err
from .web.routers.health import router as health_router
from .web.routers.lamlog_router import router as lamlog_router


def create_app(settings: Settings | None = None, lamlog: LamLog | None = None) -> FastAPI:
    settings = settings or get_settings()
    lamlog = lamlog or LamLog(
        SQLiteStore(settings.lamlog_db_path),
        app_version=settings.app_version,
        environment=settings.environment,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if settings.is_prod() and settings.dev_auth_enabled:
            raise RuntimeError("dev_auth_enabled must be false in production")
        lamlog.info(EventType.APP_STARTED, "startup", status="ok")
        yield
        lamlog.info(EventType.APP_STOPPED, "shutdown", status="ok")

    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
    app.state.settings = settings
    app.state.lamlog = lamlog
    app.state.session_manager = SessionManager(settings.session_secret)
    app.state.connection_factory = default_connection_factory
    app.state.run_store = RunStore()
    app.state.metadata_store = MetadataStore(settings.metadata_db_path)
    app.state.results_store = ResultsStore(settings.results_db_path)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "X-Correlation-ID"],
    )

    @app.middleware("http")
    async def correlation_and_security(request: Request, call_next):
        cid = request.headers.get("X-Correlation-ID") or new_correlation_id()
        request.state.correlation_id = cid
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = cid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        if settings.is_prod():
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError):
        cid = getattr(request.state, "correlation_id", "unknown")
        if exc.http_status >= 500:
            lamlog.error(EventType.APP_ERROR, "api_error", error=exc,
                         correlation_id=cid, error_code=exc.code.value)
        return JSONResponse(
            status_code=exc.http_status,
            content=err(exc.code, exc.message, cid, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        cid = getattr(request.state, "correlation_id", "unknown")
        return JSONResponse(
            status_code=400,
            content=err(ErrorCode.VALIDATION_ERROR, "Invalid request", cid),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        cid = getattr(request.state, "correlation_id", "unknown")
        lamlog.error(EventType.APP_ERROR, "unhandled", error=exc,
                     correlation_id=cid, error_code=ErrorCode.INTERNAL_ERROR.value)
        return JSONResponse(
            status_code=500,
            content=err(ErrorCode.INTERNAL_ERROR, "An unexpected error occurred", cid),
        )

    for r in (health_router, auth_router, connections_router, discovery_router,
              metadata_router, profiling_router, chat_router, lamlog_router):
        app.include_router(r)

    _mount_frontend(app)
    return app


def _mount_frontend(app: FastAPI) -> None:
    """Serve the built React app (web/dist) from the same origin as the API, so
    the whole product runs as ONE process on ONE port — no separate dev server,
    proxy, or CORS. If web/dist is absent, the API still runs headless."""
    dist = Path(__file__).resolve().parents[2] / "web" / "dist"
    index = dist / "index.html"
    if not index.is_file():
        print(f"[dpu] frontend NOT mounted (no build at {dist}). "
              "Run ./run.sh or `cd web && npm run build`. Serving API only.", flush=True)
        return
    print(f"[dpu] frontend mounted from {dist} — open http://localhost:<port>/", flush=True)
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        # API 404s stay JSON; everything else serves a real file or the SPA shell
        if full_path.startswith("api"):
            return JSONResponse(status_code=404, content={"success": False, "data": None,
                                "error": {"code": "NOT_FOUND", "message": "Not found"},
                                "correlationId": "unknown"})
        candidate = dist / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index)

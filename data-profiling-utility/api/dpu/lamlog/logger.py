"""LamLog logger. The single entry point every Data Profiling Utility operation
logs through. Handles correlation/run-ID propagation, redaction, and safe failure
behavior (buffering + health flag) so a LamLog outage never crashes a request."""

from __future__ import annotations

import contextvars
import uuid
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

from .contract import LamLogEvent, LogLevel
from .redaction import safe_error, sanitize_mapping, scrub_text
from .store import SQLiteStore

# Ambient context propagated across a request without threading args everywhere.
_ctx: contextvars.ContextVar[dict[str, Any]] = contextvars.ContextVar("lamlog_ctx", default={})

_CONTEXT_FIELDS = {
    "correlation_id", "request_id", "session_id", "run_id", "parent_operation_id",
    "user_id", "user_role", "auth_method", "server", "database", "db_schema", "environment",
}


def new_correlation_id() -> str:
    return "corr-" + uuid.uuid4().hex


def new_run_id() -> str:
    return "run-" + uuid.uuid4().hex


class LamLog:
    """Structured logger backed by a queryable store, with safe-failure buffering."""

    def __init__(
        self,
        store: SQLiteStore | None = None,
        app_version: str = "0.1.0",
        environment: str = "dev",
        buffer_size: int = 500,
    ):
        self.store = store if store is not None else SQLiteStore(":memory:")
        self.app_version = app_version
        self.environment = environment
        self._buffer: deque[LamLogEvent] = deque(maxlen=buffer_size)
        self._available = True

    # -- availability (Section 10.7) ------------------------------------
    @property
    def available(self) -> bool:
        return self._available

    def status(self) -> dict[str, Any]:
        return {
            "available": self._available,
            "buffered_events": len(self._buffer),
            "message": "LamLog is currently unavailable" if not self._available else "OK",
        }

    # -- context propagation (Section 10.6) -----------------------------
    @contextmanager
    def bind(self, **fields: Any):
        """Bind correlation/run/user context for the duration of the block."""
        current = dict(_ctx.get())
        current.update({k: v for k, v in fields.items() if k in _CONTEXT_FIELDS})
        token = _ctx.set(current)
        try:
            yield current
        finally:
            _ctx.reset(token)

    def current_correlation_id(self) -> str | None:
        return _ctx.get().get("correlation_id")

    # -- emit -----------------------------------------------------------
    def emit(
        self,
        event_type: str,
        operation: str,
        level: LogLevel | str = LogLevel.INFORMATION,
        error: BaseException | None = None,
        **fields: Any,
    ) -> LamLogEvent:
        ctx = dict(_ctx.get())
        merged = {**ctx, **{k: v for k, v in fields.items() if v is not None}}

        error_category = merged.pop("error_category", None)
        error_message = merged.pop("error_message_safe", None)
        if error is not None:
            error_category, error_message = safe_error(error)
            if level == LogLevel.INFORMATION:
                level = LogLevel.ERROR

        # split known fields vs extras; sanitize everything
        known = {k: v for k, v in merged.items() if k in _ALLOWED}
        extras = sanitize_mapping({k: v for k, v in merged.items() if k not in _ALLOWED})

        event = LamLogEvent(
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            level=level.value if isinstance(level, LogLevel) else str(level),
            event_type=event_type,
            operation=operation,
            app_version=self.app_version,
            environment=known.pop("environment", self.environment),
            error_category=error_category,
            error_message_safe=scrub_text(error_message) if error_message else None,
            extra=extras,
            **known,
        )
        self._persist(event)
        return event

    def _persist(self, event: LamLogEvent) -> None:
        try:
            # flush any buffered events first (best effort)
            while self._buffer:
                self.store.write(self._buffer[0])
                self._buffer.popleft()
            self.store.write(event)
            self._available = True
        except Exception:
            # never let logging crash an operation (Section 10.7)
            self._available = False
            self._buffer.append(event)

    # -- convenience helpers -------------------------------------------
    def info(self, event_type: str, operation: str, **f: Any) -> LamLogEvent:
        return self.emit(event_type, operation, LogLevel.INFORMATION, **f)

    def warning(self, event_type: str, operation: str, **f: Any) -> LamLogEvent:
        return self.emit(event_type, operation, LogLevel.WARNING, **f)

    def error(self, event_type: str, operation: str, error: BaseException | None = None,
              **f: Any) -> LamLogEvent:
        return self.emit(event_type, operation, LogLevel.ERROR, error=error, **f)

    def query(self, **kwargs: Any) -> list[dict[str, Any]]:
        return self.store.query(**kwargs)

    def summary(self, start: str | None = None) -> dict[str, Any]:
        s = self.store.summary(start)
        s["availability"] = self.status()
        return s


# fields accepted directly onto the event (rest go to `extra`)
_ALLOWED = {
    "correlation_id", "request_id", "session_id", "run_id", "parent_operation_id",
    "user_id", "user_role", "auth_method", "server", "database", "db_schema",
    "object_type", "object_name", "phase", "duration_ms", "status", "error_code",
    "retry_count", "records_evaluated", "objects_completed", "objects_failed",
    "objects_skipped", "environment", "app_name",
}

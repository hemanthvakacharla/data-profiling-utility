"""LamLog — the mandatory centralized logging component for the Data Profiling
Utility. Import `LamLog` and log every operational/security/profiling event
through it. Never write secrets or raw PHI/PII (redaction is enforced here)."""

from __future__ import annotations

from .contract import EventType, LamLogEvent, LogLevel
from .logger import LamLog, new_correlation_id, new_run_id
from .redaction import safe_error, sanitize_mapping, scrub_text
from .store import SQLiteStore

__all__ = [
    "LamLog", "LamLogEvent", "LogLevel", "EventType", "SQLiteStore",
    "new_correlation_id", "new_run_id", "safe_error", "sanitize_mapping", "scrub_text",
]

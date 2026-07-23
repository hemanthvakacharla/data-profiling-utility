"""LamLog event contract. The structured record every Data Profiling Utility
operation is logged through. Stdlib-only (no external deps)."""

from __future__ import annotations

import enum
from dataclasses import asdict, dataclass, field
from typing import Any


class LogLevel(str, enum.Enum):
    DEBUG = "DEBUG"
    INFORMATION = "INFORMATION"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class EventType:
    """Well-known event types. Arbitrary strings are also accepted, but using
    these keeps the LamLog UI filters and dashboards consistent."""

    # application
    APP_STARTED = "APP_STARTED"
    APP_STOPPED = "APP_STOPPED"
    CONFIG_LOADED = "CONFIG_LOADED"
    HEALTH_CHECK = "HEALTH_CHECK_COMPLETED"
    APP_ERROR = "UNEXPECTED_APPLICATION_ERROR"
    # authentication
    SIGN_IN_INITIATED = "SIGN_IN_INITIATED"
    AUTH_SUCCEEDED = "AUTHENTICATION_SUCCEEDED"
    AUTH_FAILED = "AUTHENTICATION_FAILED"
    MFA_INITIATED = "MFA_CHALLENGE_INITIATED"
    MFA_COMPLETED = "MFA_COMPLETED"
    MFA_DENIED = "MFA_DENIED"
    CONDITIONAL_ACCESS_FAILURE = "CONDITIONAL_ACCESS_FAILURE"
    USER_SIGNED_OUT = "USER_SIGNED_OUT"
    SESSION_EXPIRED = "SESSION_EXPIRED"
    AUTHORIZATION_DENIED = "AUTHORIZATION_DENIED"
    # connection
    SERVER_SELECTED = "SERVER_SELECTED"
    CONNECTION_TEST_INITIATED = "CONNECTION_TEST_INITIATED"
    CONNECTION_TEST_SUCCEEDED = "CONNECTION_TEST_SUCCEEDED"
    CONNECTION_TEST_FAILED = "CONNECTION_TEST_FAILED"
    CONNECTION_TIMED_OUT = "CONNECTION_TIMED_OUT"
    DATABASE_DISCOVERY_STARTED = "DATABASE_DISCOVERY_STARTED"
    DATABASE_DISCOVERY_COMPLETED = "DATABASE_DISCOVERY_COMPLETED"
    DATABASE_DISCOVERY_FAILED = "DATABASE_DISCOVERY_FAILED"
    DATABASE_SELECTED = "DATABASE_SELECTED"
    SCHEMA_DISCOVERY_STARTED = "SCHEMA_DISCOVERY_STARTED"
    SCHEMA_DISCOVERY_COMPLETED = "SCHEMA_DISCOVERY_COMPLETED"
    OBJECT_METADATA_STARTED = "OBJECT_METADATA_RETRIEVAL_STARTED"
    OBJECT_METADATA_COMPLETED = "OBJECT_METADATA_RETRIEVAL_COMPLETED"
    OBJECT_METADATA_FAILED = "OBJECT_METADATA_RETRIEVAL_FAILED"
    # profiling (used by later phases)
    PROFILING_RUN_CREATED = "PROFILING_RUN_CREATED"
    PROFILING_RUN_STARTED = "PROFILING_RUN_STARTED"
    PROFILING_RUN_COMPLETED = "PROFILING_RUN_COMPLETED"
    PROFILING_RUN_FAILED = "PROFILING_RUN_FAILED"
    PHI_PII_FINDING = "PHI_PII_FINDING_IDENTIFIED"


# Fields that must NEVER be stored (Section 10.5). Case-insensitive key match.
FORBIDDEN_KEYS = frozenset(
    {
        "password", "pwd", "secret", "client_secret", "access_token", "refresh_token",
        "id_token", "identity_token", "authorization", "auth_header", "private_key",
        "connection_string", "connectionstring", "session_cookie", "cookie",
        "raw_value", "raw_values", "sample_value", "sample_values", "security_answer",
    }
)


@dataclass
class LamLogEvent:
    """One structured LamLog record. All fields optional except the essentials so
    that a caller only supplies what applies to the operation."""

    timestamp_utc: str
    level: str
    event_type: str
    operation: str
    app_name: str = "Data Profiling Utility"
    app_version: str = ""
    environment: str = ""
    correlation_id: str | None = None
    request_id: str | None = None
    session_id: str | None = None
    run_id: str | None = None
    parent_operation_id: str | None = None
    user_id: str | None = None
    user_role: str | None = None
    auth_method: str | None = None
    server: str | None = None
    database: str | None = None
    db_schema: str | None = None
    object_type: str | None = None
    object_name: str | None = None
    phase: str | None = None
    duration_ms: int | None = None
    status: str | None = None
    error_category: str | None = None
    error_code: str | None = None
    error_message_safe: str | None = None
    retry_count: int | None = None
    records_evaluated: int | None = None
    objects_completed: int | None = None
    objects_failed: int | None = None
    objects_skipped: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

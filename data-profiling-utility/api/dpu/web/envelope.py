"""Consistent response envelope + typed error taxonomy (Section 18)."""

from __future__ import annotations

import enum
from typing import Any


class ErrorCode(str, enum.Enum):
    AUTHENTICATION_REQUIRED = "AUTHENTICATION_REQUIRED"
    AUTHORIZATION_FAILED = "AUTHORIZATION_FAILED"
    MFA_REQUIRED = "MFA_REQUIRED"
    CONNECTION_FAILED = "CONNECTION_FAILED"
    CONNECTION_TIMEOUT = "CONNECTION_TIMEOUT"
    DATABASE_NOT_FOUND = "DATABASE_NOT_FOUND"
    DATABASE_ACCESS_DENIED = "DATABASE_ACCESS_DENIED"
    METADATA_RETRIEVAL_FAILED = "METADATA_RETRIEVAL_FAILED"
    PROFILE_VALIDATION_FAILED = "PROFILE_VALIDATION_FAILED"
    PROFILE_EXECUTION_FAILED = "PROFILE_EXECUTION_FAILED"
    PROFILE_CANCELLED = "PROFILE_CANCELLED"
    LAMLOG_UNAVAILABLE = "LAMLOG_UNAVAILABLE"
    EXPORT_FAILED = "EXPORT_FAILED"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"


_HTTP_STATUS = {
    ErrorCode.AUTHENTICATION_REQUIRED: 401,
    ErrorCode.MFA_REQUIRED: 401,
    ErrorCode.AUTHORIZATION_FAILED: 403,
    ErrorCode.DATABASE_ACCESS_DENIED: 403,
    ErrorCode.DATABASE_NOT_FOUND: 404,
    ErrorCode.CONNECTION_TIMEOUT: 504,
    ErrorCode.VALIDATION_ERROR: 400,
    ErrorCode.PROFILE_VALIDATION_FAILED: 400,
}


class ApiError(Exception):
    """Raised anywhere in the API; rendered as a safe error envelope."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        http_status: int | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}
        self.http_status = http_status or _HTTP_STATUS.get(code, 500)


def ok(data: Any, correlation_id: str) -> dict[str, Any]:
    return {"success": True, "data": data, "error": None, "correlationId": correlation_id}


def err(code: ErrorCode, message: str, correlation_id: str,
        details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "success": False,
        "data": None,
        "error": {"code": code.value, "message": message, "details": details or {}},
        "correlationId": correlation_id,
    }

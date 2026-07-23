"""Connection request/response models."""

from __future__ import annotations

from pydantic import BaseModel, Field

AUTH_MODES = {"entra_mfa", "entra_service_principal", "managed_identity", "sql_login"}


class ConnectionRequest(BaseModel):
    connection_name: str | None = None
    server_type: str = "database_engine"
    server: str = Field(min_length=1, max_length=256)
    database: str | None = None
    auth_mode: str = "entra_mfa"
    encrypt: bool = True
    trust_server_certificate: bool = False
    connection_timeout: int = Field(default=30, ge=1, le=300)


class TestConnectionResult(BaseModel):
    status: str  # "succeeded" | "failed"
    server: str
    authenticated_identity: str | None = None
    latency_ms: int | None = None
    server_version: str | None = None
    encryption: str | None = None
    error_category: str | None = None
    error_code: str | None = None
    guidance: str | None = None
    correlation_id: str

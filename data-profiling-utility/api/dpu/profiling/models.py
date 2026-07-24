"""Profiling run request/response models."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ObjectRef(BaseModel):
    schema_name: str
    table: str


class RunOptions(BaseModel):
    sample_rows: int = Field(default=200, ge=1, le=5000)
    confidence_threshold: int = Field(default=50, ge=0, le=100)


class RunRequest(BaseModel):
    server: str = Field(min_length=1)
    database: str = Field(min_length=1)
    objects: list[ObjectRef] = Field(min_length=1)
    options: RunOptions = RunOptions()


class RunStatus(BaseModel):
    run_id: str
    status: str  # created | running | completed | failed
    phase: str | None = None
    objects_total: int = 0
    objects_completed: int = 0
    objects_failed: int = 0
    percent: int = 0
    # per-table outcome so a partial failure is visible, not hidden
    table_statuses: list[dict] = []
    started_at: str | None = None
    completed_at: str | None = None
    server: str | None = None
    database: str | None = None
    error_message_safe: str | None = None
    correlation_id: str | None = None


class RunSummary(BaseModel):
    tables_profiled: int = 0
    columns_profiled: int = 0
    rows_evaluated: int = 0
    sensitive_columns: int = 0
    by_classification: dict[str, int] = {}
    by_risk: dict[str, int] = {}
    duration_ms: int | None = None


class RunResults(BaseModel):
    run_id: str
    summary: RunSummary
    columns: list[dict[str, Any]]
    findings: list[dict[str, Any]]  # table-level quasi-identifier findings

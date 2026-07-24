"""In-memory profiling run store (single-node). Thread-safe. Persistence to a
durable store is a later concern; runs reset on restart."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any


@dataclass
class RunRecord:
    run_id: str
    status: str = "created"
    phase: str | None = None
    objects_total: int = 0
    objects_completed: int = 0
    started_at: str | None = None
    completed_at: str | None = None
    server: str | None = None
    database: str | None = None
    correlation_id: str | None = None
    user_id: str | None = None
    error_message_safe: str | None = None
    objects_failed: int = 0
    columns: list[dict[str, Any]] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    table_statuses: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)

    @property
    def percent(self) -> int:
        if self.objects_total == 0:
            return 0
        return int(100 * self.objects_completed / self.objects_total)


class RunStore:
    def __init__(self) -> None:
        self._runs: dict[str, RunRecord] = {}
        self._lock = threading.Lock()

    def create(self, run_id: str, **fields: Any) -> RunRecord:
        with self._lock:
            rec = RunRecord(run_id=run_id, **fields)
            self._runs[run_id] = rec
            return rec

    def get(self, run_id: str) -> RunRecord | None:
        with self._lock:
            return self._runs.get(run_id)

    def list(self, limit: int = 50) -> list[RunRecord]:
        with self._lock:
            return list(self._runs.values())[-limit:][::-1]

    def update(self, run_id: str, **fields: Any) -> None:
        with self._lock:
            rec = self._runs.get(run_id)
            if rec:
                for k, v in fields.items():
                    setattr(rec, k, v)

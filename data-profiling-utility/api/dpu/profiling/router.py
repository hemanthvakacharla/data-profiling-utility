"""Profiling run routes: create/start, status, results, sensitive findings, history."""

from __future__ import annotations

import threading

from fastapi import APIRouter, Depends, Request

from ..auth.models import AuthUser
from ..lamlog import EventType, LamLog
from ..web.deps import get_correlation_id, get_lamlog, require_user
from ..web.envelope import ApiError, ErrorCode, ok
from .models import RunRequest, RunResults, RunStatus, RunSummary
from .service import execute_run, start_run

router = APIRouter(prefix="/api/runs", tags=["profiling"])


def _status(rec) -> dict:
    return RunStatus(
        run_id=rec.run_id, status=rec.status, phase=rec.phase,
        objects_total=rec.objects_total, objects_completed=rec.objects_completed,
        objects_failed=rec.objects_failed, table_statuses=rec.table_statuses,
        percent=rec.percent, started_at=rec.started_at, completed_at=rec.completed_at,
        server=rec.server, database=rec.database, error_message_safe=rec.error_message_safe,
        correlation_id=rec.correlation_id,
    ).model_dump()


@router.post("")
def create_run(req: RunRequest, request: Request,
               user: AuthUser = Depends(require_user),
               lamlog: LamLog = Depends(get_lamlog),
               correlation_id: str = Depends(get_correlation_id)):
    store = request.app.state.run_store
    run_id = start_run(store, req, correlation_id, user.user_id)
    lamlog.info(EventType.PROFILING_RUN_CREATED, "create-run", correlation_id=correlation_id,
                run_id=run_id, server=req.server, database=req.database, user_id=user.user_id,
                objects_completed=0)
    factory = request.app.state.connection_factory
    settings = request.app.state.settings
    # run in a background thread so the client can poll status/progress
    threading.Thread(
        target=execute_run,
        args=(store, lamlog, factory, settings, req, run_id,
              request.app.state.results_store),
        daemon=True
    ).start()
    return ok(_status(store.get(run_id)), correlation_id)


@router.get("")
def list_runs(request: Request, user: AuthUser = Depends(require_user),
              correlation_id: str = Depends(get_correlation_id)):
    runs = [_status(r) for r in request.app.state.run_store.list()]
    return ok({"runs": runs}, correlation_id)


@router.get("/{run_id}/status")
def run_status(run_id: str, request: Request, user: AuthUser = Depends(require_user),
               correlation_id: str = Depends(get_correlation_id)):
    rec = request.app.state.run_store.get(run_id)
    if not rec:
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Run not found", http_status=404)
    return ok(_status(rec), correlation_id)


@router.get("/{run_id}/results")
def run_results(run_id: str, request: Request, user: AuthUser = Depends(require_user),
                correlation_id: str = Depends(get_correlation_id)):
    rec = request.app.state.run_store.get(run_id)
    if not rec:
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Run not found", http_status=404)
    # partially_completed runs still have real results for the tables that worked
    if rec.status not in ("completed", "partially_completed"):
        raise ApiError(ErrorCode.PROFILE_EXECUTION_FAILED,
                       f"Run is '{rec.status}', results not ready", http_status=409)
    results = RunResults(run_id=run_id, summary=RunSummary(**rec.summary),
                         columns=rec.columns, findings=rec.findings)
    return ok(results.model_dump(), correlation_id)


@router.get("/{run_id}/sensitive")
def sensitive_findings(run_id: str, request: Request, user: AuthUser = Depends(require_user),
                       correlation_id: str = Depends(get_correlation_id)):
    rec = request.app.state.run_store.get(run_id)
    if not rec:
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Run not found", http_status=404)
    threshold = 50
    sensitive = [
        c for c in rec.columns
        if c.get("confidence_score", 0) >= threshold
        and c.get("sensitive_type") not in (None, "NONE")
        and c.get("classification") not in ("NON_SENSITIVE", "UNKNOWN")
    ]
    return ok({"findings": sensitive, "count": len(sensitive)}, correlation_id)

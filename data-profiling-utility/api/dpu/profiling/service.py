"""Profiling execution. Reuses the standalone engine end-to-end: MetadataDiscovery
for columns, SafeSampler for bounded sampling, and Orchestrator for detection +
scoring + cross-column context. Runs per-table for real progress + LamLog events."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from ..connections.models import ConnectionRequest
from ..lamlog import EventType, LamLog, new_run_id, safe_error
from .models import RunRequest
from .store import RunStore

_CONFIRMED_NON_SENSITIVE = {"NON_SENSITIVE", "UNKNOWN"}


def start_run(store: RunStore, req: RunRequest, correlation_id: str, user_id: str | None) -> str:
    run_id = new_run_id()
    store.create(
        run_id, status="created", server=req.server, database=req.database,
        correlation_id=correlation_id, user_id=user_id,
        objects_total=len(req.objects),
        started_at=datetime.now(timezone.utc).isoformat(),
    )
    return run_id


def execute_run(store: RunStore, lamlog: LamLog, connection_factory, settings,
                req: RunRequest, run_id: str, results_store=None) -> None:
    """Synchronous execution (the router runs this in a background thread).

    `results_store` (optional) persists the request and per-table results durably
    so they survive restarts and can be queried later by history and chat."""
    from phi_pii_profiler.config import AppConfig, load_config, load_rules
    from phi_pii_profiler.metadata import MetadataDiscovery
    from phi_pii_profiler.models import ColumnMetadata
    from phi_pii_profiler.orchestrator import Orchestrator
    from phi_pii_profiler.sampling import SafeSampler

    rec = store.get(run_id)
    cid = rec.correlation_id if rec else correlation_none()
    user_id = rec.user_id if rec else None
    started = datetime.now(timezone.utc)
    store.update(run_id, status="running", phase="connecting")
    if results_store is not None:
        results_store.create_request(
            run_id, server=req.server, database_name=req.database,
            max_rows=req.options.sample_rows, requested_by=user_id, correlation_id=cid,
            objects_total=len(req.objects), execution_mode="application",
        )
        results_store.add_request_objects(
            run_id, [{"schema_name": o.schema_name, "table": o.table,
                      "database_name": req.database} for o in req.objects])
        results_store.update_request(run_id, status="running")
    lamlog.info(EventType.PROFILING_RUN_STARTED, "profile", correlation_id=cid, run_id=run_id,
                server=req.server, database=req.database, user_id=user_id,
                objects_completed=0, records_evaluated=0)

    try:
        conn = connection_factory(
            ConnectionRequest(server=req.server, database=req.database, auth_mode="entra_mfa"),
            settings,
        )
        engine_cfg: AppConfig = load_config()
        engine_cfg.connection.server = req.server
        engine_cfg.connection.database = req.database
        engine_cfg.sampling.default_rows = req.options.sample_rows
        engine_cfg.detection.confidence_threshold = req.options.confidence_threshold
        rules = load_rules()

        store.update(run_id, phase="discovering metadata")
        all_columns = MetadataDiscovery(conn, engine_cfg).discover_columns()
        selected = {(o.schema_name, o.table) for o in req.objects}
        by_table: dict[tuple[str, str], list[ColumnMetadata]] = defaultdict(list)
        for c in all_columns:
            if (c.schema_name, c.table_name) in selected:
                by_table[(c.schema_name, c.table_name)].append(c)

        sampler = SafeSampler(conn, engine_cfg, rules.get("exclusions", {}))

        def sample_fn(meta):
            return sampler.sample_column(meta, req.options.sample_rows) \
                if sampler.should_sample(meta) else None

        columns: list[dict[str, Any]] = []
        findings: list[dict[str, Any]] = []
        table_statuses: list[dict[str, Any]] = []
        rows_evaluated = 0
        done = 0
        failed = 0
        for (schema, table), metas in by_table.items():
            store.update(run_id, phase=f"profiling {schema}.{table}")
            lamlog.info(EventType.SCHEMA_DISCOVERY_COMPLETED, "profile-table", correlation_id=cid,
                        run_id=run_id, server=req.server, database=req.database,
                        db_schema=schema, object_name=table, phase="table_started")
            # PER-TABLE ISOLATION: one failing table must never abort the run or
            # discard results already produced for other tables.
            try:
                # Batched prefetch: few queries per table instead of one per
                # column (wide tables used to time out), and nulls are preserved
                # so null_percentage is accurate.
                samples = sampler.sample_table(metas, req.options.sample_rows)

                def table_sample_fn(meta, _s=samples):
                    return _s.get(meta.column_name)

                result = Orchestrator(engine_cfg, rules, run_id).run(
                    metas, sample_fn=table_sample_fn
                )
                for cr in result.column_results:
                    d = cr.model_dump(mode="json")
                    columns.append(d)
                    rows_evaluated += d.get("sample_count", 0) or 0
                for tf in result.table_findings:
                    findings.append(tf.model_dump(mode="json"))
                table_statuses.append({"schema_name": schema, "table": table,
                                       "status": "completed", "error": None})
                if results_store is not None:
                    # persist THIS table's results immediately (incremental)
                    table_cols = [c.model_dump(mode="json") for c in result.column_results]
                    results_store.save_table_result(run_id, req.database, schema, table,
                                                    table_cols)
                    results_store.set_object_status(run_id, schema, table, "completed")
            except Exception as table_exc:
                failed += 1
                _cat, msg = safe_error(table_exc)
                table_statuses.append({"schema_name": schema, "table": table,
                                       "status": "failed", "error": msg})
                if results_store is not None:
                    results_store.set_object_status(run_id, schema, table, "failed",
                                                    error_code="TABLE_PROFILE_FAILED", error=msg)
                    results_store.save_error(run_id, req.database, schema, table, "profiling",
                                             "TABLE_PROFILE_FAILED", msg, cid)
                lamlog.error(EventType.PROFILING_RUN_FAILED, "profile-table", error=table_exc,
                             correlation_id=cid, run_id=run_id, server=req.server,
                             database=req.database, db_schema=schema, object_name=table,
                             status="table_failed")
            done += 1
            # INCREMENTAL PERSISTENCE: save after every table, not at the end.
            store.update(run_id, objects_completed=done, objects_failed=failed,
                         columns=columns, findings=findings, table_statuses=table_statuses)

        summary = _summarize(columns, findings, req.options.confidence_threshold,
                             len(by_table), rows_evaluated, started)
        sensitive = summary["sensitive_columns"]
        if sensitive:
            lamlog.info(EventType.PHI_PII_FINDING, "profile", correlation_id=cid, run_id=run_id,
                        server=req.server, database=req.database, records_evaluated=rows_evaluated,
                        status=f"{sensitive}_sensitive_columns")
        # A run with some failed tables is "partially_completed", not "failed":
        # the successful tables' results are real and must remain available.
        if failed == 0:
            final_status = "completed"
        elif failed < len(by_table):
            final_status = "partially_completed"
        else:
            final_status = "failed"
        summary["tables_failed"] = failed
        if results_store is not None:
            results_store.update_request(
                run_id, status=final_status,
                completed_at=datetime.now(timezone.utc).isoformat(),
                objects_completed=done, objects_failed=failed)
        store.update(run_id, status=final_status, phase=final_status,
                     completed_at=datetime.now(timezone.utc).isoformat(),
                     columns=columns, findings=findings, summary=summary,
                     table_statuses=table_statuses, objects_failed=failed)
        lamlog.info(EventType.PROFILING_RUN_COMPLETED, "profile", correlation_id=cid, run_id=run_id,
                    server=req.server, database=req.database, status=final_status,
                    objects_completed=done, objects_failed=failed,
                    records_evaluated=rows_evaluated, duration_ms=summary["duration_ms"])
        try:
            conn.close()
        except Exception:
            pass
    except Exception as exc:
        _category, message = safe_error(exc)
        store.update(run_id, status="failed", phase="failed",
                     completed_at=datetime.now(timezone.utc).isoformat(),
                     error_message_safe=message)
        lamlog.error(EventType.PROFILING_RUN_FAILED, "profile", error=exc,
                     correlation_id=cid, run_id=run_id, server=req.server, database=req.database)


def _summarize(columns, findings, threshold, tables, rows_evaluated, started) -> dict[str, Any]:
    by_class: dict[str, int] = defaultdict(int)
    by_risk: dict[str, int] = defaultdict(int)
    sensitive = 0
    for c in columns:
        confirmed = (c.get("confidence_score", 0) >= threshold
                     and c.get("sensitive_type") not in (None, "NONE")
                     and c.get("classification") not in _CONFIRMED_NON_SENSITIVE)
        if confirmed:
            sensitive += 1
            by_class[c["classification"]] += 1
            by_risk[c["privacy_risk_level"]] += 1
    return {
        "tables_profiled": tables,
        "columns_profiled": len(columns),
        "rows_evaluated": rows_evaluated,
        "sensitive_columns": sensitive,
        "by_classification": dict(by_class),
        "by_risk": dict(by_risk),
        "duration_ms": int((datetime.now(timezone.utc) - started).total_seconds() * 1000),
    }


def correlation_none() -> str:
    return "unknown"

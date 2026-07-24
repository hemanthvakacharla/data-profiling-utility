"""Chat answer engine.

Every answer is built from the LOCAL metadata cache and PERSISTED profiling
results — never by querying source table data, and never by generating SQL.
If a table has not been profiled, we say so and offer to profile it.
"""

from __future__ import annotations

from typing import Any

from .intents import Intent, classify, parse_fqn, suggestions_for


def _ctx_level(ctx: dict[str, Any]) -> str:
    if ctx.get("table"):
        return "table"
    if ctx.get("schema"):
        return "schema"
    if ctx.get("database"):
        return "database"
    return "root"


def answer(question: str, ctx: dict[str, Any], metadata_store, results_store,
           connection_id: str = "default") -> dict[str, Any]:
    """Return {answer, intent, data, source, suggestions, actions, context}."""
    intent = classify(question)
    level = _ctx_level(ctx)
    db, schema, table = ctx.get("database"), ctx.get("schema"), ctx.get("table")

    # typed "database.schema.table" -> validate against the cache and set context
    if intent is Intent.SELECT_CONTEXT:
        fqn = parse_fqn(question)
        d, s, t = fqn  # type: ignore[misc]
        cached = metadata_store.list_columns(connection_id, d, s, t)
        if not cached:
            return _reply(
                f"I can't find **{d}.{s}.{t}** in the cached metadata. "
                "Refresh metadata, or pick from the lists below.",
                intent, source="metadata cache", suggestions=suggestions_for("root"))
        ctx.update({"database": d, "schema": s, "table": t})
        return _reply(f"Context set to **{d}.{s}.{t}** ({len(cached)} columns).",
                      intent, data={"columns": len(cached)}, source="metadata cache",
                      suggestions=suggestions_for("table"), context=ctx)

    if intent in (Intent.HELP, Intent.UNKNOWN):
        msg = ("What profiling information would you like to know?" if intent is Intent.HELP
               else "I didn't recognise that. Here's what I can answer:")
        return _reply(msg, intent, source="guide", suggestions=suggestions_for(level), context=ctx)

    if intent is Intent.LIST_DATABASES:
        rows = metadata_store.list_databases(connection_id)
        names = [r["database_name"] for r in rows]
        return _reply(
            f"{len(names)} database(s) in the cached metadata: " + ", ".join(names)
            if names else "No cached databases yet — refresh metadata first.",
            intent, data={"databases": names}, source="metadata cache",
            suggestions=["Which database would you like to explore?"], context=ctx)

    if intent is Intent.LIST_SCHEMAS:
        if not db:
            return _need("a database", intent, ctx, metadata_store, connection_id)
        rows = metadata_store.list_schemas(connection_id, db)
        names = [r["schema_name"] for r in rows]
        return _reply(f"{db} has {len(names)} schema(s): " + ", ".join(names),
                      intent, data={"schemas": names}, source="metadata cache",
                      suggestions=["Which schema would you like to explore?"], context=ctx)

    if intent is Intent.LIST_TABLES:
        if not db:
            return _need("a database", intent, ctx, metadata_store, connection_id)
        rows = metadata_store.list_objects(connection_id, db, schema)
        names = [f"{r['schema_name']}.{r['object_name']}" for r in rows]
        scope = f"{db}.{schema}" if schema else db
        return _reply(f"{scope} has {len(names)} table(s)/view(s): " + ", ".join(names[:50]),
                      intent, data={"tables": names}, source="metadata cache",
                      suggestions=["Which table would you like to know about?"], context=ctx)

    if intent is Intent.SHOW_COLUMNS:
        if not (db and schema and table):
            return _need("a table", intent, ctx, metadata_store, connection_id)
        cols = metadata_store.list_columns(connection_id, db, schema, table)
        listing = [{"column": c["column_name"], "type": c["data_type"],
                    "nullable": bool(c["nullable_flag"])} for c in cols]
        return _reply(f"**{schema}.{table}** has {len(listing)} columns.",
                      intent, data={"columns": listing}, source="metadata cache",
                      suggestions=suggestions_for("table"), context=ctx)

    # ---- answers that need PERSISTED profiling results ----
    if intent in (Intent.PROFILE_SUMMARY, Intent.NULL_ANALYSIS, Intent.SENSITIVE_FINDINGS,
                  Intent.UNIQUENESS, Intent.LAST_PROFILED, Intent.SHOW_ERRORS):
        if not (db and schema and table):
            if intent is Intent.SENSITIVE_FINDINGS and db:
                found = results_store.findings_for_scope(db, schema)
                tables = sorted({f"{f['schema_name']}.{f['table_name']}" for f in found})
                return _reply(
                    f"{len(found)} sensitive finding(s) across {len(tables)} table(s) in "
                    f"{schema or db}: " + ", ".join(tables[:25])
                    if found else f"No sensitive findings recorded for {schema or db} yet.",
                    intent, data={"findings": found[:100], "tables": tables},
                    source="persisted profiling results", context=ctx,
                    suggestions=suggestions_for(level))
            return _need("a table", intent, ctx, metadata_store, connection_id)

        latest = results_store.latest_run_for_table(db, schema, table)
        if not latest:
            return _reply(
                f"**{schema}.{table}** has not been profiled yet, so I have no results to "
                "answer from. I can start a profiling run for it.",
                intent, source="persisted profiling results", context=ctx,
                actions=[{"action": "start_profile", "database": db,
                          "schema_name": schema, "table": table}],
                suggestions=["Start a new profiling run for this table."])

        run_id = latest["run_id"]
        cols = results_store.columns_for_table(db, schema, table, run_id)

        if intent is Intent.LAST_PROFILED:
            return _reply(
                f"**{schema}.{table}** was last profiled on {latest['completed_at']} "
                f"(run {run_id}).", intent, data={"run": latest},
                source=f"run {run_id}", context=ctx, suggestions=suggestions_for("table"))

        if intent is Intent.PROFILE_SUMMARY:
            sensitive = [c for c in cols if (c.get("confidence_score") or 0) >= 50
                         and c.get("sensitive_type") not in (None, "NONE")]
            high_null = [c for c in cols if (c.get("null_percentage") or 0) > 20]
            return _reply(
                f"The latest profile for **{schema}.{table}** covers "
                f"{latest['column_count']} columns ({latest['row_count']} values sampled). "
                f"{len(high_null)} column(s) have a null rate above 20%, and "
                f"{len(sensitive)} column(s) were classified as possible PHI/PII. "
                f"Completed {latest['completed_at']}.",
                intent, data={"summary": latest, "sensitive": len(sensitive),
                              "high_null": len(high_null)},
                source=f"run {run_id}", context=ctx,
                actions=[{"action": "view_sensitive"}, {"action": "view_nulls"},
                         {"action": "start_profile", "database": db,
                          "schema_name": schema, "table": table}],
                suggestions=suggestions_for("table"))

        if intent is Intent.NULL_ANALYSIS:
            ranked = sorted(cols, key=lambda c: c.get("null_percentage") or 0, reverse=True)
            top = [{"column": c["column_name"], "null_percentage": c["null_percentage"]}
                   for c in ranked if (c.get("null_percentage") or 0) > 0][:20]
            return _reply(
                f"{len(top)} column(s) in **{schema}.{table}** contain nulls."
                if top else f"No columns with nulls were recorded for **{schema}.{table}**.",
                intent, data={"columns": top}, source=f"run {run_id}", context=ctx,
                suggestions=suggestions_for("table"))

        if intent is Intent.UNIQUENESS:
            ranked = sorted(cols, key=lambda c: c.get("uniqueness_percentage") or 0, reverse=True)
            top = [{"column": c["column_name"], "uniqueness": c["uniqueness_percentage"]}
                   for c in ranked][:20]
            return _reply(f"Most-unique columns in **{schema}.{table}**.", intent,
                          data={"columns": top}, source=f"run {run_id}", context=ctx,
                          suggestions=suggestions_for("table"))

        if intent is Intent.SENSITIVE_FINDINGS:
            findings = results_store.findings_for_table(db, schema, table)
            listing = [{"column": f["column_name"], "classification": f["classification"],
                        "confidence": f["confidence_score"], "severity": f["severity"],
                        "masked_evidence": f["masked_evidence"],
                        "review_status": f["review_status"]} for f in findings]
            return _reply(
                f"{len(listing)} column(s) in **{schema}.{table}** were classified as possible "
                "PHI/PII. Detection is probabilistic — please review before acting."
                if listing else f"No sensitive findings recorded for **{schema}.{table}**.",
                intent, data={"findings": listing}, source=f"run {run_id}", context=ctx,
                suggestions=suggestions_for("table"))

        if intent is Intent.SHOW_ERRORS:
            errs = [e for e in results_store.errors(run_id) if e["table_name"] == table]
            return _reply(
                f"{len(errs)} error(s) recorded for **{schema}.{table}** in run {run_id}."
                if errs else f"No errors recorded for **{schema}.{table}**.",
                intent, data={"errors": errs}, source=f"run {run_id}", context=ctx,
                suggestions=suggestions_for("table"))

    if intent is Intent.RUN_HISTORY:
        runs = results_store.list_runs(20)
        return _reply(f"{len(runs)} recent profiling run(s).", intent,
                      data={"runs": runs}, source="persisted profiling results",
                      context=ctx, suggestions=suggestions_for(level))

    if intent is Intent.START_PROFILE:
        if not (db and schema and table):
            return _need("a table", intent, ctx, metadata_store, connection_id)
        return _reply(
            f"Ready to profile **{schema}.{table}**. Confirm to start the run.",
            intent, source="guide", context=ctx,
            actions=[{"action": "start_profile", "database": db,
                      "schema_name": schema, "table": table}],
            suggestions=["Start a new profiling run for this table."])

    return _reply("I didn't recognise that.", Intent.UNKNOWN, source="guide",
                  suggestions=suggestions_for(level), context=ctx)


def _need(what: str, intent: Intent, ctx: dict, metadata_store, connection_id: str) -> dict:
    """Ask the user to pick context, offering the cached options."""
    if what == "a database" or not ctx.get("database"):
        opts = [r["database_name"] for r in metadata_store.list_databases(connection_id)]
        return _reply("Which database would you like to explore?", intent,
                      data={"choices": opts, "choice_type": "database"},
                      source="metadata cache", context=ctx, suggestions=opts[:10])
    if not ctx.get("schema"):
        opts = [r["schema_name"] for r in
                metadata_store.list_schemas(connection_id, ctx["database"])]
        return _reply("Which schema would you like to explore?", intent,
                      data={"choices": opts, "choice_type": "schema"},
                      source="metadata cache", context=ctx, suggestions=opts[:10])
    opts = [r["object_name"] for r in
            metadata_store.list_objects(connection_id, ctx["database"], ctx.get("schema"))]
    return _reply("Which table would you like to know about?", intent,
                  data={"choices": opts, "choice_type": "table"},
                  source="metadata cache", context=ctx, suggestions=opts[:10])


def _reply(text: str, intent: Intent, data: dict | None = None, source: str = "",
           suggestions: list[str] | None = None, actions: list[dict] | None = None,
           context: dict | None = None) -> dict[str, Any]:
    return {
        "answer": text,
        "intent": intent.value,
        "data": data or {},
        "source": source,
        "suggestions": suggestions or [],
        "actions": actions or [],
        "context": context or {},
    }

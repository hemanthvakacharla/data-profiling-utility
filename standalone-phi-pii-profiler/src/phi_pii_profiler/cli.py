"""Typer CLI. Flags map to config overrides; no command accepts raw SQL."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.table import Table

from .application import Application
from .config import load_config, load_rules
from .exceptions import PhiPiiError
from .safe_logging import redact

app = typer.Typer(help="Standalone rule-based PHI/PII column identifier for Microsoft Fabric.")
console = Console()


def _overrides(
    server: str | None,
    database: str | None,
    auth_mode: str | None,
    include_views: bool | None,
) -> dict[str, Any]:
    ov: dict[str, Any] = {}
    conn: dict[str, Any] = {}
    if server:
        conn["server"] = server
    if database:
        conn["database"] = database
    if conn:
        ov["connection"] = conn
    if auth_mode:
        ov["authentication"] = {"mode": auth_mode}
    if include_views is not None:
        ov["scan"] = {"include_views": include_views}
    return ov


def _build_app(overrides: dict[str, Any]) -> Application:
    config = load_config(overrides=overrides)
    return Application(config, load_rules())


@app.command("validate-config")
def validate_config() -> None:
    """Validate configuration and rule files."""
    try:
        application = _build_app({})
        application.validate_config()
        console.print("[green]Configuration and rules are valid.[/green]")
    except PhiPiiError as exc:
        console.print(f"[red]Config error:[/red] {redact(str(exc))}")
        raise typer.Exit(code=1) from exc


@app.command("connection-test")
def connection_test(
    server: str = typer.Option(None, help="Fabric SQL endpoint"),
    database: str = typer.Option(None),
    auth_mode: str = typer.Option(None, help="interactive_browser | azure_cli"),
) -> None:
    """Authenticate and verify connectivity (SELECT 1)."""
    try:
        application = _build_app(_overrides(server, database, auth_mode, None))
        ok = application.connection_test()
        console.print("[green]Connection OK[/green]" if ok else "[red]Connection failed[/red]")
        raise typer.Exit(code=0 if ok else 1)
    except PhiPiiError as exc:
        console.print(f"[red]Error:[/red] {redact(str(exc))}")
        raise typer.Exit(code=1) from exc


@app.command()
def discover(
    server: str = typer.Option(None),
    database: str = typer.Option(None),
    auth_mode: str = typer.Option(None),
    include_views: bool = typer.Option(False, "--include-views"),
) -> None:
    """Discover schemas/tables/columns (metadata only — no values read)."""
    try:
        application = _build_app(_overrides(server, database, auth_mode, include_views))
        columns = application.discover()
        table = Table(title=f"Discovered {len(columns)} columns")
        for h in ("schema", "table", "type", "column", "data_type", "nullable"):
            table.add_column(h)
        for c in columns[:200]:
            table.add_row(
                c.schema_name, c.table_name, c.object_type, c.column_name,
                c.data_type, str(c.nullable),
            )
        console.print(table)
        if len(columns) > 200:
            console.print(f"... and {len(columns) - 200} more")
    except PhiPiiError as exc:
        console.print(f"[red]Error:[/red] {redact(str(exc))}")
        raise typer.Exit(code=1) from exc


@app.command()
def scan(
    server: str = typer.Option(None, help="Fabric SQL endpoint"),
    database: str = typer.Option(None),
    auth_mode: str = typer.Option(None, help="interactive_browser | azure_cli"),
    schema: str = typer.Option(None, help="Schema name or glob (e.g. claims or *)"),
    table: str = typer.Option(None, help="Table name or glob"),
    column: str = typer.Option(None, help="Column name or glob"),
    scan_all: bool = typer.Option(False, "--all", help="Scan all schemas"),
    include_views: bool = typer.Option(False, "--include-views"),
    metadata_only: bool = typer.Option(False, "--metadata-only"),
    name_analysis_only: bool = typer.Option(False, "--name-analysis-only"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show plan; do not connect"),
    sample_rows: int = typer.Option(None, "--sample-rows"),
    confidence_threshold: int = typer.Option(None, "--confidence-threshold"),
    output: Path = typer.Option(Path("./output"), "--output"),
    overwrite: bool = typer.Option(False, "--overwrite"),
) -> None:
    """Scan a database/schema/table/column and classify probable PHI/PII."""
    try:
        ov = _overrides(server, database, auth_mode, include_views)
        scan_ov: dict[str, Any] = ov.get("scan", {})
        if schema and not scan_all:
            scan_ov["include_schemas"] = [schema]
        if table:
            scan_ov["include_tables"] = [table]
        if scan_ov:
            ov["scan"] = scan_ov
        det: dict[str, Any] = {}
        if confidence_threshold is not None:
            det["confidence_threshold"] = confidence_threshold
        if det:
            ov["detection"] = det

        application = _build_app(ov)

        if dry_run:
            console.print("[yellow]Dry run — no connection made.[/yellow]")
            console.print(f"server={application.config.connection.server or '(unset)'} "
                          f"database={application.config.connection.database or '(unset)'}")
            console.print(f"schemas={application.config.scan.include_schemas} "
                          f"tables={application.config.scan.include_tables} "
                          f"include_views={application.config.scan.include_views}")
            console.print(f"sampling.enabled={application.config.sampling.enabled} "
                          f"default_rows={application.config.sampling.default_rows}")
            return

        result = application.scan(
            output_dir=output,
            metadata_only=metadata_only,
            name_analysis_only=name_analysis_only,
            sample_rows=sample_rows,
            overwrite=overwrite,
        )
        console.print(application.summary(result))
        console.print(f"[green]Reports written to[/green] {output / result.manifest['run_id']}")
    except PhiPiiError as exc:
        console.print(f"[red]Error:[/red] {redact(str(exc))}")
        raise typer.Exit(code=1) from exc
    except FileExistsError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1) from exc

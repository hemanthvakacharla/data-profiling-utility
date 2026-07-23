"""Report artifacts, orchestrator modes, connection guard, and CLI wiring."""

from __future__ import annotations

import json
import sys
import types

import pytest
from typer.testing import CliRunner

from phi_pii_profiler.cli import app
from phi_pii_profiler.config import load_config, load_rules
from phi_pii_profiler.connection import FabricSqlConnection
from phi_pii_profiler.exceptions import UnsafeQueryError
from phi_pii_profiler.models import ColumnMetadata
from phi_pii_profiler.orchestrator import Orchestrator
from phi_pii_profiler.reporting import console_summary, render_html, write_reports

runner = CliRunner()


def _columns() -> list[ColumnMetadata]:
    spec = [("email_address", "nvarchar"), ("ssn", "nvarchar"), ("widget_color", "nvarchar")]
    return [
        ColumnMetadata(
            schema_name="dbo", table_name="member", object_type="BASE TABLE",
            column_name=name, ordinal_position=i, data_type=dt,
            max_length=255, nullable=True, estimated_table_rows=100,
        )
        for i, (name, dt) in enumerate(spec, start=1)
    ]


VALUES = {
    "email_address": ["a@b.com"] * 120,
    "ssn": ["536-90-4432"] * 120,
    "widget_color": ["red", "blue"] * 60,
}


@pytest.fixture(scope="module")
def scan():
    orch = Orchestrator(load_config(), load_rules(), run_id="testrun")
    return orch.run(_columns(), sample_fn=lambda m: VALUES[m.column_name])


def test_pipeline_classifies_expected_columns(scan) -> None:
    by_name = {r.column_name: r for r in scan.column_results}
    assert by_name["email_address"].sensitive_type.value == "EMAIL_ADDRESS"
    assert by_name["email_address"].confidence_score >= 50
    assert by_name["ssn"].sensitive_type.value == "SSN"
    assert by_name["widget_color"].sensitive_type.value == "NONE"


def test_manifest_fields(scan) -> None:
    m = scan.manifest
    assert m["run_id"] == "testrun"
    assert m["mode"] == "full_scan"
    assert m["n_columns"] == 3
    assert m["n_tables"] == 1
    assert m["rule_version"]
    assert m["application_version"]


def test_metadata_only_mode_reads_no_values() -> None:
    orch = Orchestrator(load_config(), load_rules(), run_id="metaonly")

    def explode(meta):  # must never be called
        raise AssertionError("sampling attempted in metadata-only mode")

    result = orch.run(_columns(), sample_fn=explode, metadata_only=True)
    assert result.manifest["mode"] == "metadata_only"
    assert all(r.sample_count == 0 for r in result.column_results)
    # name-only evidence still classifies
    assert {r.column_name for r in result.column_results if r.confidence_score > 0}


def test_name_analysis_only_mode() -> None:
    orch = Orchestrator(load_config(), load_rules(), run_id="nameonly")
    result = orch.run(_columns(), sample_fn=lambda m: VALUES[m.column_name],
                      name_analysis_only=True)
    assert result.manifest["mode"] == "name_analysis_only"
    assert all(r.sample_count == 0 for r in result.column_results)


def test_skipped_columns_recorded() -> None:
    orch = Orchestrator(load_config(), load_rules(), run_id="skipped")
    result = orch.run(_columns(), sample_fn=lambda m: None)
    assert len(result.manifest["skipped_columns"]) == 3


def test_write_reports_creates_all_artifacts(tmp_path, scan) -> None:
    artifacts = write_reports(tmp_path, "testrun", scan.manifest, scan.column_results,
                              scan.table_findings, ["csv", "json", "html"])
    run_dir = tmp_path / "testrun"
    names = {p.name for p in run_dir.iterdir()}
    assert {"column_results.csv", "column_results.json", "table_summary.json",
            "report.html", "run_manifest.json"} <= names
    assert artifacts


def test_json_report_roundtrips(tmp_path, scan) -> None:
    write_reports(tmp_path, "testrun", scan.manifest, scan.column_results,
                  scan.table_findings, ["json"])
    data = json.loads((tmp_path / "testrun" / "column_results.json").read_text())
    assert len(data) == 3
    assert {"column_name", "classification", "confidence_score"} <= set(data[0])


def test_csv_report_has_header_and_rows(tmp_path, scan) -> None:
    write_reports(tmp_path, "testrun", scan.manifest, scan.column_results,
                  scan.table_findings, ["csv"])
    lines = (tmp_path / "testrun" / "column_results.csv").read_text().strip().splitlines()
    assert len(lines) == 4  # header + 3 columns
    assert "confidence_score" in lines[0]


def test_html_is_self_contained(scan) -> None:
    html = render_html(scan.manifest, scan.column_results, scan.table_findings)
    assert "<html" in html.lower() or "<!doctype" in html.lower() or "<style" in html.lower()
    for external in ("http://", "https://", "cdn."):
        assert external not in html


def test_console_summary_is_plain_text(scan) -> None:
    summary = console_summary(scan.column_results, scan.table_findings)
    assert isinstance(summary, str) and summary.strip()


def test_only_requested_formats_written(tmp_path, scan) -> None:
    write_reports(tmp_path, "onlycsv", scan.manifest, scan.column_results,
                  scan.table_findings, ["csv"])
    names = {p.name for p in (tmp_path / "onlycsv").iterdir()}
    assert "column_results.csv" in names
    assert "report.html" not in names


# ---- connection guard ----------------------------------------------------

def test_connection_rejects_unsafe_query_before_connecting() -> None:
    conn = FabricSqlConnection(load_config())
    with pytest.raises(UnsafeQueryError):
        conn.execute_query("DROP TABLE dbo.member")


def test_connection_string_has_encryption_and_no_secrets() -> None:
    cfg = load_config(overrides={"connection": {"server": "s", "database": "d"}})
    cs = FabricSqlConnection(cfg)._build_connection_string()
    assert "Encrypt=yes" in cs
    assert "TrustServerCertificate=no" in cs
    for secret_word in ("PWD=", "Password=", "AccessToken="):
        assert secret_word not in cs


def test_close_is_safe_when_never_connected() -> None:
    FabricSqlConnection(load_config()).close()


def test_execute_query_uses_pyodbc_and_returns_dicts(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeCursor:
        description = [("val",)]

        def execute(self, q, p):
            self.q = q

        def fetchall(self):
            return [("x",)]

        def close(self):
            pass

    class FakeConn:
        timeout = 0

        def cursor(self):
            return FakeCursor()

        def close(self):
            pass

    fake_pyodbc = types.ModuleType("pyodbc")
    fake_pyodbc.connect = lambda *a, **k: FakeConn()  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pyodbc", fake_pyodbc)

    conn = FabricSqlConnection(load_config(), token=type("T", (), {"as_odbc_struct": lambda s: b""})())
    assert conn.execute_query("SELECT TOP (1) [val] FROM [dbo].[t]") == [{"val": "x"}]
    assert conn.test_connection() is False  # fake returns "x", not 1


# ---- CLI -----------------------------------------------------------------

def test_cli_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "scan" in result.stdout


def test_cli_validate_config() -> None:
    result = runner.invoke(app, ["validate-config"])
    assert result.exit_code == 0
    assert "valid" in result.stdout.lower()


def test_cli_scan_dry_run_does_not_connect() -> None:
    result = runner.invoke(
        app, ["scan", "--dry-run", "--server", "s.example.com", "--database", "db"]
    )
    assert result.exit_code == 0
    assert "dry run" in result.stdout.lower()
    assert "s.example.com" in result.stdout

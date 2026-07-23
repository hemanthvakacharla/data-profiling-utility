"""Application wiring: discovery -> sampling -> scan -> report, with a fake DB."""

from __future__ import annotations

import pytest

from phi_pii_profiler.application import Application
from phi_pii_profiler.config import load_config, load_rules

COLUMNS = [
    {"schema_name": "dbo", "table_name": "member", "object_type": "BASE TABLE",
     "column_name": "email_address", "ordinal_position": 1, "data_type": "nvarchar",
     "max_length": 255, "precision": None, "scale": None, "is_nullable": "YES"},
    {"schema_name": "dbo", "table_name": "member", "object_type": "BASE TABLE",
     "column_name": "photo", "ordinal_position": 2, "data_type": "varbinary",
     "max_length": None, "precision": None, "scale": None, "is_nullable": "YES"},
]


class FakeConn:
    """Stands in for FabricSqlConnection: metadata, row counts, and samples."""

    def __init__(self):
        self.closed = False
        self.queries: list[str] = []

    def execute_query(self, query, parameters=None):
        self.queries.append(query)
        if "INFORMATION_SCHEMA" in query:
            return COLUMNS
        if "sys.partitions" in query:
            return [{"schema_name": "dbo", "table_name": "member", "row_count": 10}]
        return [{"val": "user@example.com"}] * 120

    def test_connection(self):
        return True

    def close(self):
        self.closed = True


@pytest.fixture
def application():
    return Application(load_config(), load_rules(), connection=FakeConn())


def test_run_id_is_unique() -> None:
    assert Application.new_run_id() != Application.new_run_id()


def test_connection_test_delegates_and_closes(application) -> None:
    assert application.connection_test() is True
    assert application._connection.closed is True


def test_discover_returns_metadata_and_closes(application) -> None:
    cols = application.discover()
    assert [c.column_name for c in cols] == ["email_address", "photo"]
    assert application._connection.closed is True


def test_scan_writes_reports_and_classifies(application, tmp_path) -> None:
    result = application.scan(output_dir=tmp_path)
    by_name = {r.column_name: r for r in result.column_results}
    assert by_name["email_address"].sensitive_type.value == "EMAIL_ADDRESS"
    assert by_name["email_address"].confidence_score >= 50
    run_dir = tmp_path / result.manifest["run_id"]
    assert (run_dir / "column_results.csv").exists()
    assert (run_dir / "run_manifest.json").exists()


def test_scan_skips_binary_columns(application, tmp_path) -> None:
    result = application.scan(output_dir=tmp_path)
    assert "dbo.member.photo" in result.manifest["skipped_columns"]


def test_scan_never_issues_select_star(application, tmp_path) -> None:
    application.scan(output_dir=tmp_path)
    assert all("*" not in q for q in application._connection.queries)


def test_scan_refuses_to_overwrite_without_flag(application, tmp_path) -> None:
    result = application.scan(output_dir=tmp_path)
    run_dir = tmp_path / result.manifest["run_id"]
    with pytest.raises(FileExistsError):
        application._write(tmp_path, result.manifest["run_id"], result, overwrite=False)
    assert run_dir.exists()


def test_overwrite_flag_allows_rewrite(application, tmp_path) -> None:
    result = application.scan(output_dir=tmp_path)
    application._write(tmp_path, result.manifest["run_id"], result, overwrite=True)


def test_summary_is_text(application, tmp_path) -> None:
    result = application.scan(output_dir=tmp_path)
    assert isinstance(application.summary(result), str)


def test_validate_config_passes(application) -> None:
    application.validate_config()


def test_from_config_builds_with_overrides() -> None:
    app = Application.from_config({"connection": {"server": "s.example.com"}})
    assert app.config.connection.server == "s.example.com"
    assert app.rules["scoring"]["weights"]

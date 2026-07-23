"""Metadata discovery (with a fake connection) and authentication wiring."""

from __future__ import annotations

import pytest

from phi_pii_profiler.authentication import SQL_COPT_SS_ACCESS_TOKEN, AccessToken, acquire_token
from phi_pii_profiler.config import AuthConfig, load_config
from phi_pii_profiler.exceptions import AuthenticationError, MetadataError
from phi_pii_profiler.metadata import MetadataDiscovery

COLUMN_ROWS = [
    {"schema_name": "dbo", "table_name": "member", "object_type": "BASE TABLE",
     "column_name": "email", "ordinal_position": 1, "data_type": "nvarchar",
     "max_length": 255, "precision": None, "scale": None, "is_nullable": "YES"},
    {"schema_name": "dbo", "table_name": "member_vw", "object_type": "VIEW",
     "column_name": "email", "ordinal_position": 1, "data_type": "nvarchar",
     "max_length": 255, "precision": None, "scale": None, "is_nullable": "NO"},
    {"schema_name": "sys", "table_name": "objects", "object_type": "BASE TABLE",
     "column_name": "name", "ordinal_position": 1, "data_type": "nvarchar",
     "max_length": 128, "precision": None, "scale": None, "is_nullable": "YES"},
]

ROWCOUNT_ROWS = [{"schema_name": "dbo", "table_name": "member", "row_count": 4242}]


class FakeConn:
    def __init__(self, columns=None, rowcounts=None, fail_columns=False):
        self.columns = COLUMN_ROWS if columns is None else columns
        self.rowcounts = ROWCOUNT_ROWS if rowcounts is None else rowcounts
        self.fail_columns = fail_columns
        self.queries: list[str] = []

    def execute_query(self, query, parameters=None):
        self.queries.append(query)
        if "INFORMATION_SCHEMA" in query:
            if self.fail_columns:
                raise RuntimeError("boom")
            return self.columns
        return self.rowcounts


def test_discovery_filters_system_schemas_and_views() -> None:
    cfg = load_config()
    cols = MetadataDiscovery(FakeConn(), cfg).discover_columns()
    names = {(c.schema_name, c.table_name) for c in cols}
    assert ("dbo", "member") in names
    assert ("sys", "objects") not in names       # excluded schema
    assert ("dbo", "member_vw") not in names     # views off by default


def test_views_included_when_enabled() -> None:
    cfg = load_config()
    cfg.scan.include_views = True
    cols = MetadataDiscovery(FakeConn(), cfg).discover_columns()
    assert any(c.object_type == "VIEW" for c in cols)


def test_table_include_pattern_applied() -> None:
    cfg = load_config()
    cfg.scan.include_tables = ["nomatch*"]
    assert MetadataDiscovery(FakeConn(), cfg).discover_columns() == []


def test_table_exclude_pattern_applied() -> None:
    cfg = load_config()
    cfg.scan.exclude_tables = ["member"]
    assert MetadataDiscovery(FakeConn(), cfg).discover_columns() == []


def test_metadata_fields_and_rowcount_attached() -> None:
    cfg = load_config()
    col = MetadataDiscovery(FakeConn(), cfg).discover_columns()[0]
    assert col.column_name == "email"
    assert col.data_type == "nvarchar"
    assert col.max_length == 255
    assert col.nullable is True
    assert col.estimated_table_rows == 4242


def test_rowcount_failure_is_tolerated() -> None:
    class NoRowCounts(FakeConn):
        def execute_query(self, query, parameters=None):
            if "sys.partitions" in query:
                raise RuntimeError("no permission")
            return super().execute_query(query, parameters)

    cfg = load_config()
    col = MetadataDiscovery(NoRowCounts(), cfg).discover_columns()[0]
    assert col.estimated_table_rows is None


def test_metadata_query_reads_no_values() -> None:
    cfg = load_config()
    conn = FakeConn()
    MetadataDiscovery(conn, cfg).discover_columns()
    joined = " ".join(conn.queries)
    assert "INFORMATION_SCHEMA.COLUMNS" in joined
    assert "*" not in joined  # explicit columns only


def test_discovery_error_wrapped() -> None:
    cfg = load_config()
    with pytest.raises(MetadataError):
        MetadataDiscovery(FakeConn(fail_columns=True), cfg).discover_columns()


# ---- authentication -------------------------------------------------------

def test_token_packed_as_length_prefixed_utf16() -> None:
    packed = AccessToken(_raw="abc").as_odbc_struct()
    assert packed[:4] == (6).to_bytes(4, "little")  # 3 chars * 2 bytes
    assert packed[4:] == "abc".encode("utf-16-le")


def test_odbc_attribute_constant() -> None:
    assert SQL_COPT_SS_ACCESS_TOKEN == 1256


def test_unsupported_auth_mode_raises() -> None:
    with pytest.raises(AuthenticationError, match="unsupported"):
        acquire_token(AuthConfig(mode="password"))


def test_auth_selects_interactive_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    captured = {}

    class FakeCred:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def get_token(self, scope):
            captured["scope"] = scope
            return type("T", (), {"token": "tok"})()

    import azure.identity as azid  # type: ignore[import-not-found]

    monkeypatch.setattr(azid, "InteractiveBrowserCredential", FakeCred, raising=False)
    token = acquire_token(AuthConfig(mode="interactive_browser", tenant_id="t1"))
    assert captured["tenant_id"] == "t1"
    assert captured["scope"] == "https://database.windows.net/.default"
    assert token.as_odbc_struct()


def test_auth_selects_azure_cli(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeCliCred:
        def get_token(self, scope):
            return type("T", (), {"token": "cli-tok"})()

    import azure.identity as azid  # type: ignore[import-not-found]

    monkeypatch.setattr(azid, "AzureCliCredential", FakeCliCred, raising=False)
    assert acquire_token(AuthConfig(mode="azure_cli")).as_odbc_struct()


def test_auth_failure_does_not_leak_details(monkeypatch: pytest.MonkeyPatch) -> None:
    class Boom:
        def __init__(self, **kwargs):
            pass

        def get_token(self, scope):
            raise RuntimeError("secret-token-value-should-not-appear")

    import azure.identity as azid  # type: ignore[import-not-found]

    monkeypatch.setattr(azid, "InteractiveBrowserCredential", Boom, raising=False)
    with pytest.raises(AuthenticationError) as exc:
        acquire_token(AuthConfig(mode="interactive_browser"))
    assert "secret-token-value-should-not-appear" not in str(exc.value)

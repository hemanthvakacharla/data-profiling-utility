"""Query guard: only internally generated, single, read-only SELECTs may run."""

from __future__ import annotations

import pytest

from phi_pii_profiler.exceptions import UnsafeQueryError
from phi_pii_profiler.query_guard import assert_safe_query, quote_identifier


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM dbo.member",
        "select  *   from dbo.member",
        "SELECT TOP (10) * FROM dbo.member",
    ],
)
def test_select_star_rejected(sql: str) -> None:
    with pytest.raises(UnsafeQueryError):
        assert_safe_query(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE dbo.member",
        "DELETE FROM dbo.member",
        "UPDATE dbo.member SET x = 1",
        "INSERT INTO dbo.member VALUES (1)",
        "ALTER TABLE dbo.member ADD x INT",
        "TRUNCATE TABLE dbo.member",
        "MERGE dbo.member USING src ON 1=1",
        "EXEC sp_who",
        "EXECUTE sp_who",
        "CREATE TABLE t (id INT)",
        "GRANT SELECT ON dbo.member TO public",
        "REVOKE SELECT ON dbo.member FROM public",
        "DENY SELECT ON dbo.member TO public",
    ],
)
def test_ddl_dml_rejected(sql: str) -> None:
    with pytest.raises(UnsafeQueryError):
        assert_safe_query(sql)


def test_select_into_rejected() -> None:
    with pytest.raises(UnsafeQueryError):
        assert_safe_query("SELECT [a] INTO dbo.copy FROM dbo.member")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT [a] FROM dbo.t; DROP TABLE dbo.t",
        "SELECT [a] FROM dbo.t; SELECT [b] FROM dbo.u",
    ],
)
def test_multiple_statements_rejected(sql: str) -> None:
    with pytest.raises(UnsafeQueryError):
        assert_safe_query(sql)


@pytest.mark.parametrize("sql", ["SELECT [a] FROM t -- comment", "SELECT [a] /* x */ FROM t"])
def test_comment_markers_rejected(sql: str) -> None:
    with pytest.raises(UnsafeQueryError):
        assert_safe_query(sql)


@pytest.mark.parametrize("sql", ["", "   ", None])
def test_empty_query_rejected(sql: str | None) -> None:
    with pytest.raises(UnsafeQueryError):
        assert_safe_query(sql)  # type: ignore[arg-type]


def test_valid_select_allowed() -> None:
    assert_safe_query("SELECT TOP (500) [email] FROM [dbo].[member] WHERE [email] IS NOT NULL")


def test_trailing_semicolon_tolerated() -> None:
    assert_safe_query("SELECT TOP (5) [a] FROM [dbo].[t];")


@pytest.mark.parametrize(
    "ident",
    [
        "a];DROP TABLE t--",
        "a;b",
        "a[b",
        "a]b",
        "1abc",
        "",
        "col--x",
        "col'x",
        None,
    ],
)
def test_unsafe_identifiers_rejected(ident: str | None) -> None:
    with pytest.raises(UnsafeQueryError):
        quote_identifier(ident)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("ident", "expected"),
    [("email", "[email]"), ("Member Id", "[Member Id]"), ("_x1", "[_x1]")],
)
def test_safe_identifiers_quoted(ident: str, expected: str) -> None:
    assert quote_identifier(ident) == expected

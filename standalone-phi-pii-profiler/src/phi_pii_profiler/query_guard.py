"""Query guard + safe identifier quoting. Only internally generated, single,
read-only SELECT statements are permitted. User-supplied SQL is never executed."""

from __future__ import annotations

import re

from .exceptions import UnsafeQueryError

_FORBIDDEN = {
    "DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE", "MERGE",
    "EXEC", "EXECUTE", "CREATE", "GRANT", "REVOKE", "DENY", "INTO",
    "SP_", "XP_", "--", "/*", "*/",
}

_IDENT_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_ ]*$")


def quote_identifier(name: str) -> str:
    """Bracket-quote a SQL identifier after validating it. Rejects brackets,
    semicolons, and anything not matching a conservative identifier pattern."""
    if name is None or not _IDENT_OK.match(name):
        raise UnsafeQueryError(f"unsafe identifier rejected: {name!r}")
    return "[" + name.replace("]", "]]") + "]"


def assert_safe_query(sql: str) -> None:
    """Reject anything that is not a single read-only SELECT/WITH statement."""
    if sql is None or not sql.strip():
        raise UnsafeQueryError("empty query")
    stripped = sql.strip()
    # single statement only — no stray semicolons (a trailing one is tolerated)
    if stripped.rstrip(";").count(";") > 0:
        raise UnsafeQueryError("multiple statements are not allowed")
    head = stripped.lstrip("(").split(None, 1)[0].upper()
    if head not in {"SELECT", "WITH"}:
        raise UnsafeQueryError(f"only SELECT queries are allowed, got: {head}")
    upper = stripped.upper()
    for kw in _FORBIDDEN:
        # word-boundary check for keywords, substring for comment/proc markers
        if kw.isalpha():
            if re.search(rf"\b{kw}\b", upper):
                raise UnsafeQueryError(f"forbidden keyword in query: {kw}")
        elif kw in upper:
            raise UnsafeQueryError(f"forbidden token in query: {kw}")
    # No internally generated query ever needs a wildcard, so reject "*" outright.
    # This also catches forms a "SELECT *" substring check would miss, e.g.
    # "SELECT TOP (10) * FROM t".
    if "*" in stripped:
        raise UnsafeQueryError("wildcard (*) is not allowed; columns must be explicit")

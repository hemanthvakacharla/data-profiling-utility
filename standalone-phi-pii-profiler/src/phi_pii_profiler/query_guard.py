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

# Characters that can never appear in a bracket-quoted identifier.
_ILLEGAL_IDENT_CHARS = ("\x00", "\r", "\n")
_MAX_IDENT_LEN = 128  # SQL Server sysname limit


def quote_identifier(name: str) -> str:
    """Safely bracket-quote a SQL Server identifier.

    Inside [brackets] the ONLY character with special meaning is ']', which is
    escaped by doubling. So we escape rather than reject: real-world names such
    as 'order-details', '2024_sales', 'dbo$tmp', 'Order#1' and non-ASCII names
    are all legal and must profile successfully. We still reject nulls/newlines
    (which could break out of a statement) and over-long names.
    """
    if name is None or not str(name).strip():
        raise UnsafeQueryError("empty identifier rejected")
    name = str(name)
    if any(ch in name for ch in _ILLEGAL_IDENT_CHARS):
        raise UnsafeQueryError("identifier contains illegal control characters")
    if len(name) > _MAX_IDENT_LEN:
        raise UnsafeQueryError(f"identifier exceeds {_MAX_IDENT_LEN} characters")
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
